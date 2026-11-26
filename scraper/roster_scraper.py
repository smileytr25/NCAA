"""Scrape men's season rosters and exact player photo IDs from Sports Reference."""

import argparse
import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Comment
from dotenv import load_dotenv
from utility.sqlite_compat import execute_values

from utility.db import get_db_connection
from utility.rate_limiter import RateLimiter
from utility.rosters import ROSTER_SCHEMA_SQL
from utility.seed_name_mappings import SPORTS_REFERENCE_TEAM_MAPPINGS
from utility.util import get_season


BASE_URL = "https://www.sports-reference.com"
RATE_LIMITER = RateLimiter(max_requests=15, window_seconds=60)


def season_end_year(season):
    if not re.fullmatch(r"\d{4}-\d{2}", season):
        raise ValueError("Season must use YYYY-YY format, e.g. 2026-27")
    end_year = int(season[:4]) + 1
    if str(end_year)[-2:] != season[-2:]:
        raise ValueError("Season years must be consecutive")
    return end_year


def fetch_html(session, url):
    RATE_LIMITER.acquire()
    response = session.get(url, timeout=30)
    response.raise_for_status()
    # Sports Reference does not always send a charset in its HTTP headers.
    return response.content.decode("utf-8")


def find_table(html, table_id):
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", id=table_id)
    if table is None:
        for comment in soup.find_all(string=lambda value: isinstance(value, Comment)):
            if f'id="{table_id}"' in comment:
                table = BeautifulSoup(comment, "html.parser").find("table", id=table_id)
                if table is not None:
                    break
    if table is None:
        raise ValueError(f"Missing {table_id} table; existing data was not replaced")
    return table


def parse_schools(html, end_year):
    table = find_table(html, "basic_school_stats")
    schools = {}
    for link in table.select("a[href]"):
        match = re.fullmatch(rf"/cbb/schools/([^/]+)/men/{end_year}\.html", link["href"])
        if match:
            schools[match[1]] = (link.get_text(" ", strip=True), urljoin(BASE_URL, link["href"]))
    if not schools:
        raise ValueError("No team roster URLs found in the season directory")
    return schools


def parse_roster(html, season, team):
    table = find_table(html, "roster")
    rows = []
    seen = set()
    for row in table.select("tbody tr"):
        cell = row.find(attrs={"data-stat": "player"})
        if cell is None or not cell.find("a", href=True):
            continue
        player = cell.get_text(" ", strip=True)
        player_id = cell.get("data-append-csv")
        if not player_id:
            match = re.fullmatch(r"/cbb/players/([a-z0-9-]+)\.html", cell.find("a")["href"])
            player_id = match[1] if match else None
        if not player_id or not re.fullmatch(r"[a-z0-9-]+", player_id):
            raise ValueError(f"Missing or invalid player ID for {team}: {player}")
        if player_id in seen:
            raise ValueError(f"Duplicate roster ID for {team}: {player_id}")
        seen.add(player_id)

        def text(stat):
            value = row.find(attrs={"data-stat": stat})
            return (value.get_text(" ", strip=True) or None) if value else None

        weight = text("weight")
        if weight is not None and not weight.isdigit():
            raise ValueError(f"Invalid weight for {team}: {player}: {weight}")
        rows.append((season, team, player, player_id, text("number"), text("class"),
                     text("height"), int(weight) if weight is not None else None))
    if not rows:
        raise ValueError(f"Empty roster for {team}; existing data was not replaced")
    return rows


def team_key(value):
    return value.replace("–", "-").replace("—", "-").strip().casefold()


def team_resolver(connection, season):
    with connection.cursor() as cursor:
        cursor.execute("SELECT team FROM conferences WHERE season = %s", (season,))
        known = {team_key(row[0]): row[0] for row in cursor.fetchall()}
        cursor.execute("""
            SELECT source_name, canonical_name FROM name_mappings
            WHERE mapping_type = 'team'
        """)
        aliases = {}
        for source, canonical in [*cursor.fetchall(), *SPORTS_REFERENCE_TEAM_MAPPINGS.items()]:
            if team_key(canonical) in known:
                aliases.setdefault(team_key(source), set()).add(known[team_key(canonical)])
            if team_key(source) in known:
                aliases.setdefault(team_key(canonical), set()).add(known[team_key(source)])

    def resolve(name):
        key = team_key(name)
        if key in known:
            return known[key]
        candidates = aliases.get(key, set())
        if len(candidates) > 1:
            raise ValueError(f"Ambiguous team mapping for {name}: {sorted(candidates)}")
        return next(iter(candidates)) if candidates else name

    return resolve


def canonicalize_roster_teams(connection):
    """Record the Sports Reference aliases and rename rosters stored under them.

    Earlier imports kept names like "Texas Christian", which box scores, team
    pages and transfer lookups know as "TCU".
    """
    with connection.cursor() as cursor:
        renamed = 0
        for source, canonical in SPORTS_REFERENCE_TEAM_MAPPINGS.items():
            cursor.execute("""
                INSERT INTO name_mappings (mapping_type, source, source_name, canonical_name)
                VALUES ('team', 'sports-reference', %s, %s)
                ON CONFLICT (mapping_type, source, source_name) DO UPDATE SET canonical_name = EXCLUDED.canonical_name
            """, (source, canonical))
            for name in {source, source.replace("–", "-")}:
                cursor.execute("""
                    UPDATE team_season_roster SET team = %s
                    WHERE team = %s AND NOT EXISTS (
                        SELECT 1 FROM team_season_roster existing
                        WHERE existing.season = team_season_roster.season
                          AND existing.team = %s AND existing.player_id = team_season_roster.player_id)
                """, (canonical, name, canonical))
                renamed += max(cursor.rowcount or 0, 0)
    connection.commit()
    if renamed:
        print(f"Renamed {renamed} roster rows to site team names", flush=True)


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", default=get_season())
    parser.add_argument("--team", help="Limit to one team, e.g. Florida")
    parser.add_argument("--dry-run", action="store_true", help="Fetch and validate without writing")
    parser.add_argument("--migrate-only", action="store_true", help="Only create the roster table")
    args = parser.parse_args()
    try:
        end_year = season_end_year(args.season)
    except ValueError as error:
        parser.error(str(error))

    connection = get_db_connection()
    try:
        if not args.dry_run:
            with connection.cursor() as cursor:
                cursor.execute(ROSTER_SCHEMA_SQL)
            connection.commit()
            canonicalize_roster_teams(connection)
        if args.migrate_only:
            print("Roster schema ready", flush=True)
            return
        resolve = team_resolver(connection, args.season)
        connection.rollback()
        with requests.Session() as session:
            schools = parse_schools(fetch_html(session,
                f"{BASE_URL}/cbb/seasons/men/{end_year}-school-stats.html"), end_year)
            teams = [(resolve(name), url) for name, url in schools.values()]
            if args.team:
                teams = [(name, url) for name, url in teams
                         if team_key(name) == team_key(resolve(args.team))]
            if not teams:
                parser.error(f"No roster page found for {args.team} in {args.season}")
            if len({team_key(name) for name, _ in teams}) != len(teams):
                raise ValueError("Multiple school URLs resolve to the same team; fix name_mappings")
            print(f"Starting {args.season}: {len(teams)} team roster(s)", flush=True)
            total = 0
            failures = []
            for index, (team, url) in enumerate(teams, 1):
                try:
                    rows = parse_roster(fetch_html(session, url), args.season, team)
                    if not args.dry_run:
                        with connection.cursor() as cursor:
                            execute_values(cursor, """
                                INSERT INTO team_season_roster
                                    (season, team, player, player_id, jersey_number, class_year, height, weight)
                                VALUES %s
                                ON CONFLICT (season, team, player_id) DO UPDATE SET
                                    player = EXCLUDED.player,
                                    jersey_number = EXCLUDED.jersey_number,
                                    class_year = EXCLUDED.class_year,
                                    height = EXCLUDED.height, weight = EXCLUDED.weight
                            """, rows)
                        connection.commit()
                    total += len(rows)
                    print(f"[{index}/{len(teams)}] {team}: {len(rows)} players" +
                          (" (dry run)" if args.dry_run else " saved"), flush=True)
                except (requests.RequestException, ValueError) as error:
                    connection.rollback()
                    failures.append(team)
                    print(f"[{index}/{len(teams)}] {team}: FAILED: {error}", flush=True)
                    if isinstance(error, requests.HTTPError) and error.response.status_code in (403, 429):
                        raise RuntimeError("Source rate limited or denied access; stopping the scrape") from error
            print(f"Finished: {total} players; {len(failures)} failed teams", flush=True)
            if failures:
                raise RuntimeError(f"Rerun failed teams: {', '.join(failures)}")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
