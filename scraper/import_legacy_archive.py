"""Backfill canonical tables from the original NCAAPlatform ZIP export.

Check the archive offline with --check. --apply inserts missing rows only, so
more recent scraper data and manual corrections remain authoritative. Run the
derived refresh after a successful import.
"""

import argparse
import csv
from datetime import date
from io import TextIOWrapper
import math
from pathlib import Path
import unicodedata
from zipfile import ZipFile

from dotenv import load_dotenv
from utility.sqlite_compat import execute_values

from utility.db import get_db_connection
from utility.util import get_season


PREFIX = "NCAAPlatform/backend/data/"


def read_csv(archive, name):
    with archive.open(PREFIX + name) as source:
        yield from csv.DictReader(TextIOWrapper(source, encoding="utf-8-sig"))


def integer(value):
    value = str(value or "").strip()
    return int(value) if value and value.upper() != "NR" else None


def number(value):
    value = str(value or "").strip()
    if not value:
        return None
    parsed = float(value)
    return parsed if math.isfinite(parsed) else None


def player_name(value):
    return unicodedata.normalize("NFKC", value).replace("’", "'").replace("‘", "'").strip()


def prepare(archive):
    games = {}
    for row in read_csv(archive, "games.csv"):
        gameid = row["GameID"]
        game_date = date.fromisoformat(row["Date"])
        games[gameid] = (
            get_season(game_date), gameid, game_date, row["Home Team"],
            row["Away Team"], integer(row["Home Points"]),
            integer(row["Away Points"]), integer(row["Home Rank"]),
            integer(row["Away Rank"]), row["Winner"],
        )

    teams = {}
    for row in read_csv(archive, "teams.csv"):
        if row["GameID"] not in games:
            continue
        season = games[row["GameID"]][0]
        key = (season, row["GameID"], row["Team"])
        teams[key] = (season, row["GameID"], row["Team"], row["Location"],
                      integer(row["Rank"]), integer(row["Points"]), row["Result"])

    players = {}
    fields = ("MP", "FG", "FGA", "FG%", "3P", "3PA", "3P%", "2P", "2PA", "2P%",
              "FT", "FTA", "FT%", "ORB", "DRB", "TRB", "AST", "STL", "BLK",
              "TOV", "PF", "PTS", "GmSc")
    float_fields = {"MP", "FG%", "3P%", "2P%", "FT%", "GmSc"}
    for row in read_csv(archive, "players_box.csv"):
        if row["Player"] == "School Totals":
            continue
        gameid = row["GameID"]
        if gameid not in games:
            continue
        name = player_name(row["Player"])
        players[(gameid, name)] = (
            gameid, name, date.fromisoformat(row["Date"]), row["Team"], row["Opponent"],
            row["Result"], row["Role"],
            *(number(row[field]) if field in float_fields else integer(row[field]) for field in fields),
        )

    schedule = {}
    for row in read_csv(archive, "schedule.csv"):
        game_date = date.fromisoformat(row["Date"])
        season = get_season(game_date)
        key = (season, row["GameID"], row["Team"])
        schedule[key] = (
            season, row["GameID"], game_date, row["Team"], row["Opponent"],
            row["Location"].lower(), integer(row["Rank"]), integer(row["Opponent Rank"]),
        )
    return list(games.values()), list(teams.values()), list(players.values()), list(schedule.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, default=Path("NCAAPlatform.zip"))
    parser.add_argument("--check", action="store_true", help="Validate and count rows without connecting to the database")
    parser.add_argument("--dry-run", action="store_true", help="Insert in a transaction, then roll back")
    parser.add_argument("--apply", action="store_true", help="Insert missing rows into Neon")
    args = parser.parse_args()
    if sum((args.check, args.dry_run, args.apply)) != 1:
        parser.error("Choose exactly one of --check, --dry-run, or --apply")

    with ZipFile(args.zip) as archive:
        games, teams, players, schedule = prepare(archive)
    print(f"Archive rows: games={len(games)}, teams={len(teams)}, players={len(players)}, schedule_sides={len(schedule)}")
    if args.check:
        return

    load_dotenv()
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            execute_values(cursor, """
                INSERT INTO games (season, gameid, date, home_team, away_team,
                    home_points, away_points, home_rank, away_rank, winner) VALUES %s
                ON CONFLICT (season, gameid) DO NOTHING
            """, games, page_size=500)
            execute_values(cursor, """
                INSERT INTO teams (season, gameid, team, location, rank, points, result)
                VALUES %s ON CONFLICT (season, gameid, team) DO NOTHING
            """, teams, page_size=500)
            execute_values(cursor, """
                INSERT INTO players_box (gameid, player, date, team, opponent, result, role,
                    mp, fgm, fga, fg_pct, fg3m, fg3a, fg3_pct, fg2m, fg2a, fg2_pct,
                    ftm, fta, ft_pct, orb, drb, trb, ast, stl, blk, tov, pf, pts, gmsc)
                VALUES %s ON CONFLICT (gameid, player) DO NOTHING
            """, players, page_size=500)
            execute_values(cursor, """
                INSERT INTO schedule (season, gameid, date, team, opponent, location,
                    team_rank, opponent_rank) VALUES %s
                ON CONFLICT (season, gameid, team) DO NOTHING
            """, schedule, page_size=500)
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM games")
            game_count = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM players_box")
            player_count = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM schedule")
            schedule_count = cursor.fetchone()[0]
        if args.dry_run:
            connection.rollback()
        else:
            connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    label = "Dry run" if args.dry_run else "Imported"
    print(f"{label}: games={game_count}, players={player_count}, schedule_sides={schedule_count}")
    if args.apply:
        print("Now run python -m scraper.refresh_derived")


if __name__ == "__main__":
    main()
