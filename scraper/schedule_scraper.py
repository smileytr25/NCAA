"""Import scheduled and completed men's games from Sports-Reference daily pages.

Sports-Reference publishes future game cells before scores exist. This is the
database-backed version of the original NCAAPlatform schedule_builder notebook.
"""

import argparse
import time
import warnings
import re
from datetime import date, datetime, timedelta

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

from utility.db import get_db_connection
from utility.rate_limiter import RateLimiter
from utility.util import get_season


BOX_SCORES_URL = "https://www.sports-reference.com/cbb/boxscores/index.cgi"
SPORTS_REFERENCE_RATE_LIMITER = RateLimiter(max_requests=15, window_seconds=60)


def season_range(season: str) -> tuple[date, date]:
    """Return the safe NCAA calendar window for ``YYYY-YY``."""
    try:
        start_year = int(season[:4])
        if season[4] != "-":
            raise ValueError
    except (ValueError, IndexError) as error:
        raise ValueError("season must use YYYY-YY format, such as 2026-27") from error
    return date(start_year, 10, 15), date(start_year + 1, 4, 30)


def _get(session: requests.Session, target: date) -> requests.Response:
    SPORTS_REFERENCE_RATE_LIMITER.acquire()
    response = session.get(
        BOX_SCORES_URL,
        params={"month": target.month, "day": target.day, "year": target.year},
        timeout=30,
    )
    if response.status_code == 429:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            time.sleep(int(retry_after))
        SPORTS_REFERENCE_RATE_LIMITER.acquire()
        response = session.get(
            BOX_SCORES_URL,
            params={"month": target.month, "day": target.day, "year": target.year},
            timeout=30,
        )
    response.raise_for_status()
    return response


def _rank(row) -> int | None:
    span = row.find("span", class_="pollrank")
    if span is None:
        return None
    value = span.get_text(" ", strip=True).replace("(", "").replace(")", "")
    return int(value) if value.isdigit() else None


def get_day_schedule(target: date, session: requests.Session | None = None) -> list[tuple]:
    session = session or requests.Session()
    response = _get(session, target)
    return parse_day_schedule(response.text, target)


def parse_day_schedule(html: str, target: date) -> list[tuple]:
    """Read team names from the team cell, ignoring logo/box-score links."""
    soup = BeautifulSoup(html, "html.parser")
    summaries = soup.find("div", class_="game_summaries")
    if summaries is None:
        return []

    rows = []
    for game in summaries.find_all("div", class_="game_summary"):
        if "gender-m" not in game.get("class", []):
            continue
        notes = ' '.join(node.get_text(' ', strip=True) for node in game.select('.desc, .game_type, .notes'))
        if re.search(r'\b(exhibition|exh\.?|scrimmage)\b', notes, re.I):
            continue
        team_rows = game.select("table.teams > tbody > tr")
        team_rows = [row for row in team_rows if row.find("td", class_="right") is not None]
        if len(team_rows) < 2:
            continue
        away_row, home_row = team_rows[:2]
        def team_name(row):
            cell = row.find("td")
            if cell is None:
                return ""
            # Empty logo anchors can precede the school name. Some non-D-I
            # opponents have an unlinked anchor or plain text instead.
            for rank in cell.select(".pollrank"):
                rank.decompose()
            return cell.get_text(" ", strip=True)

        away_rank, home_rank = _rank(away_row), _rank(home_row)
        away_team, home_team = team_name(away_row), team_name(home_row)
        if not away_team or not home_team:
            warnings.warn(f"Skipping incomplete schedule on {target}: {away_team!r} vs {home_team!r}")
            continue
        from utility.schedule_guards import normalize_fixture
        corrected = normalize_fixture(target, away_team, home_team)
        if corrected is None:
            continue
        away_team, home_team = corrected
        gameid = f"{target.isoformat()}-{away_team}-vs-{home_team}-m"
        season = get_season(target)
        rows.extend([
            (season, gameid, target, away_team, home_team, "away", away_rank, home_rank),
            (season, gameid, target, home_team, away_team, "home", home_rank, away_rank),
        ])
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", default=get_season(), help="Season in YYYY-YY format; defaults to the current season")
    parser.add_argument("--start-date", help="Override the first date (YYYY-MM-DD)")
    parser.add_argument("--end-date", help="Override the last date (YYYY-MM-DD)")
    args = parser.parse_args()
    load_dotenv()

    default_start, default_end = season_range(args.season)
    try:
        start = datetime.strptime(args.start_date, "%Y-%m-%d").date() if args.start_date else default_start
        end = datetime.strptime(args.end_date, "%Y-%m-%d").date() if args.end_date else default_end
    except ValueError as error:
        parser.error(f"dates must use YYYY-MM-DD format: {error}")
    if end < start:
        parser.error("--end-date must be on or after --start-date")

    session = requests.Session()
    session.headers.update({"User-Agent": "Courtside schedule scraper/1.0"})
    all_rows = []
    total_days = (end - start).days + 1
    current = start
    day_index = 0
    while current <= end:
        day_index += 1
        day_rows = get_day_schedule(current, session)
        all_rows.extend(day_rows)
        print(f"Scanned {day_index}/{total_days}: {current} ({len(day_rows) // 2} games)", flush=True)
        current += timedelta(days=1)

    connection = get_db_connection()
    try:
        from utility.schedule_guards import apply_schedule_corrections
        apply_schedule_corrections(connection)
        connection.commit()
        with connection.cursor() as cursor:
            cursor.executemany("""
                INSERT INTO schedule (
                    season, gameid, date, team, opponent, location, team_rank, opponent_rank
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (season, gameid, team) DO UPDATE SET
                    date = EXCLUDED.date, opponent = EXCLUDED.opponent,
                    location = EXCLUDED.location, team_rank = EXCLUDED.team_rank,
                    opponent_rank = EXCLUDED.opponent_rank
            """, all_rows)
        connection.commit()
    finally:
        connection.close()
    print(f"Upserted {len(all_rows) // 2} games / {len(all_rows)} schedule rows for {args.season}")


if __name__ == "__main__":
    main()
