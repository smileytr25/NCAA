"""Import the NCAA tournament's explicit bracket and its final pre-event NET snapshot."""

import argparse
from datetime import date, timedelta
import json

from bs4 import BeautifulSoup
from dotenv import load_dotenv
import pandas as pd
import requests

from scraper.roster_scraper import fetch_html, season_end_year, team_resolver, team_key
from utility.db import get_db_connection
from utility.name_normalization import normalize_net_school_names
from utility.tournament import SCHEMA_SQL, parse_tournament
from utility.util import get_season

ARCHIVE_ALIASES = {
    "Hawai'i": "Hawaii", "Pennsylvania": "Penn", "Texas A&M-CC": "Texas A&M-Corpus Christi",
    "SE Missouri State": "Southeast Missouri State", "Central Connecticut State": "Central Connecticut",
    "South Carolina Upstate": "USC Upstate", "MD-Eastern Shore": "Maryland-Eastern Shore",
}

def parse_net_archive(html, snapshot_date):
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for bar in soup.select(".teamBarSmall"):
        name = bar.select_one(".teamNameSmall a")
        rank = bar.select_one(".teamRankSmall")
        record = bar.select_one(".teamRecordSmall")
        if not name or not rank or not record:
            continue
        raw = "".join(name.find_all(string=True, recursive=False)).strip()
        wins, losses = map(int, record.text.strip().split("-"))
        rows.append({"team": raw, "net_rank": int(rank.text.strip()), "wins": wins, "losses": losses,
                     "through_date": snapshot_date.isoformat()})
    if len(rows) < 350 or len({row["net_rank"] for row in rows}) != len(rows):
        raise ValueError("No complete historical NET snapshot at this date")
    # The requested date must be present in the archive's date navigation.
    if snapshot_date.isoformat() not in html:
        raise ValueError("The archive did not identify the requested snapshot date")
    return rows


def import_season(connection, season, session, dry_run=False, with_net=True):
    end_year = season_end_year(season)
    url = f"https://www.sports-reference.com/cbb/postseason/men/{end_year}-ncaa.html"
    print(f"Fetching {season} tournament: {url}", flush=True)
    bracket = parse_tournament(fetch_html(session, url), season)
    resolve = team_resolver(connection, season)
    with connection.cursor() as cursor:
        cursor.execute("SELECT team, conference FROM conferences WHERE season = %s", (season,))
        conferences = dict(cursor.fetchall())
        cursor.execute("SELECT gameid, date, home_team, away_team FROM games WHERE season = %s", (season,))
        stored_games = cursor.fetchall()
        cursor.execute("SELECT name, logo_url FROM logo_images ORDER BY season DESC")
        logos = {}
        for name, logo in cursor.fetchall():
            logos.setdefault(team_key(resolve(name)), logo)

    def canonical(raw):
        candidates = [resolve(raw), resolve(normalize_net_school_names(pd.Series([raw])).iloc[0]), ARCHIVE_ALIASES.get(raw)]
        return next((name for name in candidates if name in conferences), candidates[0])

    index = {}
    for gameid, day, home, away in stored_games:
        key = (str(day), frozenset((team_key(canonical(home)), team_key(canonical(away)))))
        index.setdefault(key, []).append(gameid)
    entrants = {}
    for game in bracket["games"]:
        for team in game["teams"]:
            team["team"] = canonical(team["team"])
            team["logo_url"] = logos.get(team_key(team["team"]))
            if game["region"] != "National":
                entrants[team["team"]] = game["region"]
        game["scores"] = {team["team"]: team["score"] for team in game["teams"]}
        matches = index.get((game["date"], frozenset(team_key(t["team"]) for t in game["teams"])), [])
        if len(matches) > 1:
            raise ValueError(f"Ambiguous stored game match: {game['id']}")
        game["gameid"] = matches[0] if matches else None
    for game in bracket["games"]:
        if game["round"] == 5:
            game["source_regions"] = [entrants[team["team"]] for team in game["teams"]]
    start = date.fromisoformat(bracket["starts_on"])
    announced = start - timedelta(days=(start.weekday() + 1) % 7 or 7)
    bracket["announced_on"] = announced.isoformat()
    bracket["source_url"] = url
    linked = sum(bool(game["gameid"]) for game in bracket["games"])
    print(f"Parsed {len(bracket['games'])} NCAA games across {len(bracket['regions'])} regions; linked {linked} stored box scores.", flush=True)
    net_rows, net_date, net_url = None, None, None
    if with_net:
        for offset in range(1, 8):
            candidate = start - timedelta(days=offset)
            net_url = f"https://bracketologists.com/date/{candidate.isoformat()}"
            print(f"Checking pre-tournament NET snapshot {candidate}…", flush=True)
            try:
                net_rows = parse_net_archive(fetch_html(session, net_url), candidate)
            except (ValueError, requests.HTTPError):
                continue
            net_date = candidate
            for row in net_rows:
                row["team"] = canonical(row["team"])
                row["conference"] = conferences.get(row["team"])
                row["logo_url"] = logos.get(team_key(row["team"]))
            missing = [row["team"] for row in net_rows if not row["conference"]]
            if missing:
                print(f"Unmapped historical NET schools: {', '.join(missing)}", flush=True)
            print(f"Recovered {len(net_rows)} NET rows dated {candidate}.", flush=True)
            break
        if net_rows is None:
            print("No historical NET snapshot recovered; the actual bracket is still available.", flush=True)
    if dry_run:
        return bracket, net_rows
    with connection.cursor() as cursor:
        cursor.execute("""
            INSERT INTO tournament_brackets (season, source_url, starts_on, announced_on, bracket_json)
            VALUES (%s,%s,%s,%s,%s::jsonb)
            ON CONFLICT (season) DO UPDATE SET source_url=EXCLUDED.source_url,
              starts_on=EXCLUDED.starts_on, announced_on=EXCLUDED.announced_on,
              bracket_json=EXCLUDED.bracket_json, updated_at=NOW()
        """, (season, url, start, announced, json.dumps(bracket)))
        if net_rows:
            cursor.execute("""
                INSERT INTO bracket_net_snapshots (season, snapshot_date, source_url, rankings)
                VALUES (%s,%s,%s,%s::jsonb)
                ON CONFLICT (season,snapshot_date) DO UPDATE SET rankings=EXCLUDED.rankings,
                  source_url=EXCLUDED.source_url, updated_at=NOW()
            """, (season, net_date, net_url, json.dumps(net_rows)))
        # Refresh a frozen simulation after source corrections.
        cursor.execute("DELETE FROM bracket_simulations WHERE season = %s", (season,))
        neutral_ids = [game["gameid"] for game in bracket["games"] if game.get("gameid")]
        cursor.execute("UPDATE schedule SET location='neutral' WHERE season=%s AND gameid=ANY(%s)", (season, neutral_ids))
        for table in ("matchups", "matchups_w_conferences"):
            cursor.execute(f"UPDATE {table} SET location='neutral',opponent_location='neutral' WHERE season=%s AND gameid=ANY(%s)", (season, neutral_ids))
    connection.commit()
    print(f"Saved {season}: {linked}/{len(bracket['games'])} games linked; NET snapshot {net_date or 'unavailable'}.", flush=True)
    return bracket, net_rows


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", default=get_season())
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--auto", action="store_true", help="Refresh seasons with March/April games; skip completed imports")
    parser.add_argument("--skip-net", action="store_true")
    args = parser.parse_args()
    connection = get_db_connection()
    try:
        if not args.dry_run:
            with connection.cursor() as cursor:
                cursor.execute(SCHEMA_SQL)
            connection.commit()
        seasons = [args.season]
        if args.auto:
            with connection.cursor() as cursor:
                cursor.execute("""SELECT DISTINCT season FROM games WHERE EXTRACT(MONTH FROM date) IN (3,4)
                    AND season NOT IN (SELECT season FROM tournament_brackets
                    WHERE jsonb_array_length(bracket_json->'games') = 67
                    AND NOT jsonb_path_exists(bracket_json, '$.games[*] ? (@.gameid == null)')
                    AND EXISTS (SELECT 1 FROM bracket_net_snapshots n WHERE n.season = tournament_brackets.season))
                    ORDER BY season DESC LIMIT 2""")
                seasons = [row[0] for row in cursor.fetchall()]
            if not seasons:
                print("Tournament archives and pre-tournament NET snapshots are up to date.", flush=True)
        with requests.Session() as session:
            for season in seasons:
                try:
                    import_season(connection, season, session, args.dry_run, not args.skip_net)
                except (requests.HTTPError, ValueError) as error:
                    if not args.auto:
                        raise
                    connection.rollback()
                    print(f"{season}: tournament source not ready: {error}", flush=True)
    finally:
        connection.close()


if __name__ == "__main__":
    main()
