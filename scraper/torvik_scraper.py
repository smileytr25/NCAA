"""Import Barttorvik T-Rank team ratings (daily snapshots) and player season ratings.

    python -m scraper.torvik_scraper                         # today's team ratings + this season's players
    python -m scraper.torvik_scraper --backfill 2025-11-03   # daily time-machine snapshots from that date (skips stored days)
    python -m scraper.torvik_scraper --players-season 2025-26
    python -m scraper.torvik_scraper --dry-run

Teams are matched to our names (``utility.external_teams``). A file whose layout checks fail, or with more than a
few Division I teams unmatched, is refused without writing anything. See ``utility.torvik`` for what each file is.
"""
import argparse
import csv
import gzip
import io
import json
from datetime import date, datetime, timedelta, timezone

from dotenv import load_dotenv

from utility.db import get_db_connection
from utility.external_http import SourceError, get, session
from utility.external_teams import load_team_index
from utility.torvik import (TORVIK_SCHEMA_SQL, LayoutError, check_team_header, parse_player_rows, parse_team_rows,
                            season_label, torvik_year)
from utility.util import arizona_today, get_season

BASE = 'https://barttorvik.com'
PER_MINUTE = 30  # One request every two seconds: Torvik is one person's site.
MAX_UNMATCHED = 3
TEAM_FIELDS = ('trank', 'conference', 'record', 'adj_oe', 'adj_oe_rank', 'adj_de', 'adj_de_rank', 'barthag',
               'adj_tempo', 'wab', 'wab_rank', 'sos', 'ncsos', 'proj_wins', 'proj_losses', 'proj_conf_wins',
               'proj_conf_losses', 'conf_record', 'qual_barthag', 'qual_games')
PLAYER_FIELDS = ('player', 'team', 'source_team', 'conference', 'class_year', 'height', 'jersey', 'role', 'hometown',
                 'games', 'min_pct', 'mpg', 'ortg', 'usage', 'efg', 'ts', 'orb_pct', 'drb_pct', 'ast_pct', 'tov_pct',
                 'blk_pct', 'stl_pct', 'ftr', 'ft_pct', 'two_pct', 'three_pct', 'three_attempts', 'rim_pct',
                 'rim_attempts', 'mid_pct', 'mid_attempts', 'dunks', 'porpag', 'dporpag', 'adj_oe', 'drtg',
                 'adj_drtg', 'bpm', 'obpm', 'dbpm', 'ppg', 'rpg', 'apg', 'recruit_rank')


def fetch_current_teams(client, season):
    """Today's team results, header-checked from the CSV."""
    text = get(client, f'{BASE}/{torvik_year(season)}_team_results.csv', PER_MINUTE).content.decode('utf-8-sig')
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        raise SourceError('Empty T-Rank team file')
    check_team_header(rows[0])
    return parse_team_rows(rows[1:])


def fetch_snapshot(client, day):
    """The time machine's team results as of ``day`` (games on ``day`` included), or None if it has none."""
    try:
        response = get(client, f'{BASE}/timemachine/team_results/{day:%Y%m%d}_team_results.json.gz', PER_MINUTE)
    except SourceError as error:
        if str(error).startswith('404'):
            return None
        raise
    body = response.content
    try:
        rows = json.loads(gzip.decompress(body) if body[:2] == b'\x1f\x8b' else body)
    except (OSError, ValueError) as error:
        raise SourceError(f'Unreadable T-Rank snapshot for {day}') from error
    return parse_team_rows(rows)


def fetch_players(client, season):
    year = torvik_year(season)
    text = get(client, f'{BASE}/getadvstats.php', PER_MINUTE, params={'year': year, 'csv': 1}).content.decode('utf-8-sig')
    return parse_player_rows(list(csv.reader(io.StringIO(text))), year)


def resolve_rows(rows, index, label):
    """Attach our team name to each row; refuse the file when too many teams are unknown."""
    matched, unknown = [], []
    for row in rows:
        team = index.resolve(row['source_team'])
        (matched if team else unknown).append(dict(row, team=team))
    if len({row['source_team'] for row in unknown}) > MAX_UNMATCHED:
        raise LayoutError(f'{label}: {len(unknown)} rows from unknown teams, e.g. {sorted({r["source_team"] for r in unknown})[:8]}')
    teams = [row['team'] for row in matched]
    duplicates = sorted({team for team in teams if teams.count(team) > 1})
    if duplicates and label.startswith('teams'):
        raise LayoutError(f'{label}: two source teams map to {duplicates}')
    return matched, sorted({row['source_team'] for row in unknown})


def store_teams(connection, season, day, rows, fetched_at):
    with connection.cursor() as cursor:
        cursor.executemany(f'''INSERT INTO torvik_ratings (season, ranking_date, team, source_team, {", ".join(TEAM_FIELDS)}, fetched_at)
            VALUES (%s, %s, %s, %s, {", ".join(["%s"] * len(TEAM_FIELDS))}, %s)
            ON CONFLICT (season, ranking_date, team) DO UPDATE SET source_team=EXCLUDED.source_team,
            {", ".join(f"{field}=EXCLUDED.{field}" for field in TEAM_FIELDS)}, fetched_at=EXCLUDED.fetched_at''',
            [(season, day, row['team'], row['source_team'], *[row[field] for field in TEAM_FIELDS], fetched_at) for row in rows])
    connection.commit()


def store_players(connection, season, rows, fetched_at):
    with connection.cursor() as cursor:
        # A season's file is complete; replace it so transfers and renamed teams never leave stale rows behind.
        cursor.execute('DELETE FROM torvik_players WHERE season=%s', (season,))
        cursor.executemany(f'''INSERT INTO torvik_players (season, torvik_pid, {", ".join(PLAYER_FIELDS)}, fetched_at)
            VALUES (%s, %s, {", ".join(["%s"] * len(PLAYER_FIELDS))}, %s)
            ON CONFLICT (season, torvik_pid) DO NOTHING''',
            [(season, row['torvik_pid'], *[row[field] for field in PLAYER_FIELDS], fetched_at) for row in rows])
    connection.commit()


def stored_days(connection, season):
    with connection.cursor() as cursor:
        cursor.execute('SELECT DISTINCT ranking_date FROM torvik_ratings WHERE season=%s', (season,))
        return {str(row[0])[:10] for row in cursor.fetchall()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--backfill', type=date.fromisoformat, help='first day of time-machine snapshots to import')
    parser.add_argument('--through', type=date.fromisoformat, help='last backfill day (default: yesterday)')
    parser.add_argument('--players-season', help='import this season\'s players (YYYY-YY) instead of the current one')
    parser.add_argument('--skip-players', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args(argv)
    load_dotenv()
    today = arizona_today()
    fetched_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
    client = session(browser=True)
    with get_db_connection() as connection:
        if not args.dry_run:
            with connection.cursor() as cursor:
                cursor.execute(TORVIK_SCHEMA_SQL)
            connection.commit()
        indexes = {}

        def index(season):
            if season not in indexes:
                indexes[season] = load_team_index(connection, season)
            return indexes[season]

        if args.backfill:
            through = args.through or today - timedelta(days=1)
            day, done, failures = args.backfill, {}, 0
            while day <= through:
                season = get_season(day)
                if season not in done:
                    done[season] = stored_days(connection, season) if not args.dry_run else set()
                if day.isoformat() not in done[season]:
                    try:
                        rows = fetch_snapshot(client, day)
                        failures = 0
                    except (SourceError, LayoutError) as error:
                        # One unreadable day is skipped (nothing stored for it); three in a row means the source changed.
                        failures += 1
                        print(f'{day}: skipped, {error}', flush=True)
                        if failures >= 3:
                            raise
                        day += timedelta(days=1)
                        continue
                    if rows is None:
                        print(f'{day}: no T-Rank snapshot', flush=True)
                    else:
                        matched, unknown = resolve_rows(rows, index(season), f'teams {day}')
                        if not args.dry_run:
                            store_teams(connection, season, day.isoformat(), matched, fetched_at)
                        print(f'{day}: {len(matched)} teams' + (f'; unmatched {unknown}' if unknown else ''), flush=True)
                day += timedelta(days=1)
        else:
            season = get_season(today)
            matched, unknown = resolve_rows(fetch_current_teams(client, season), index(season), f'teams {today}')
            if not args.dry_run:
                store_teams(connection, season, today.isoformat(), matched, fetched_at)
            print(f'T-Rank {today}: {len(matched)} teams' + (f'; unmatched {unknown}' if unknown else ''), flush=True)
        if not args.skip_players and (args.players_season or not args.backfill):
            season = args.players_season or get_season(today)
            rows = fetch_players(client, season)
            matched, unknown = resolve_rows(rows, index(season), f'players {season}')
            if not args.dry_run:
                store_players(connection, season, matched, fetched_at)
            print(f'T-Rank players {season}: {len(matched)} of {len(rows)}' +
                  (f'; teams not in Division I this season: {unknown}' if unknown else ''), flush=True)


if __name__ == '__main__':
    main()
