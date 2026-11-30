"""Backfill per-game play-by-play aggregates and ESPN lines (build plan, Stage 2).

    python -m scraper.pbp_backfill --season 2026-27 [--max-games 1500]

Walks every completed game with an ESPN event id, oldest first, fetches the
ESPN summary, runs the Stage 1 parser and writes the compact aggregates:
``pbp_games``, ``pbp_player_games``, ``pbp_player_zones``, ``pbp_pair_games``
and ``game_lines``.

* Resumable: a game already stored at the current ``analytics_version`` is
  skipped, so a second run over the same range writes nothing. Bumping the
  version re-parses every game.
* Fetch failures are recorded and retried on later runs, up to three times.
* Lines from completed-game summaries are stored as not captured pregame and
  never overwrite a line that was captured pregame.
* Raw payloads are cached in ``.local/espn/`` (git-ignored) so a re-parse or a
  replayed CI publication does not refetch.
"""
import argparse
from datetime import date, datetime, timezone
import gzip
import json
import os
from pathlib import Path
import time

from dotenv import load_dotenv
from psycopg2.extras import RealDictCursor
import requests

from utility.analytics.aggregates import game_aggregates
from utility.analytics.store import ANALYTICS_VERSION
from utility.db import get_db_connection
from utility.espn_game_summary import fetch_summary, map_sides
from utility.game_broadcasts import alias_index, pair_matches
from utility.rate_limiter import RateLimiter
from utility.util import arizona_today, get_season

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / '.local/espn'
MAX_FETCH_ATTEMPTS = 3
PLAYER_COLUMNS = ('team', 'player', 'espn_player_id', 'lineups_ok', 'points', 'clutch_points', 'seconds_on',
                  'points_for_on', 'points_against_on', 'off_poss_on', 'def_poss_on', 'seconds_off', 'points_for_off',
                  'points_against_off', 'off_poss_off', 'def_poss_off', 'rebound_chances', 'rebounds')
ZONE_COLUMNS = ('team', 'player', 'espn_player_id', 'zone', 'attempts', 'makes', 'assisted_makes')
PAIR_COLUMNS = ('team', 'player_a', 'player_b', 'espn_player_a', 'espn_player_b', 'seconds', 'points_for',
                'points_against', 'off_poss', 'def_poss')

SCHEMA = '''
CREATE TABLE IF NOT EXISTS pbp_games (
    espn_event_id TEXT PRIMARY KEY,
    gameid TEXT NOT NULL,
    season TEXT NOT NULL,
    game_date DATE NOT NULL,
    away_team TEXT NOT NULL,
    home_team TEXT NOT NULL,
    analytics_version TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT,
    fetch_attempts INTEGER NOT NULL DEFAULT 0,
    flags JSONB,
    away_lineups_ok BOOLEAN NOT NULL DEFAULT FALSE,
    home_lineups_ok BOOLEAN NOT NULL DEFAULT FALSE,
    possessions_ok BOOLEAN NOT NULL DEFAULT FALSE,
    away_possessions INTEGER,
    home_possessions INTEGER,
    game_seconds INTEGER,
    parsed_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pbp_games_season ON pbp_games (season, game_date);
CREATE INDEX IF NOT EXISTS idx_pbp_games_gameid ON pbp_games (gameid);
CREATE TABLE IF NOT EXISTS pbp_player_games (
    espn_event_id TEXT NOT NULL,
    team TEXT NOT NULL,
    player TEXT NOT NULL,
    espn_player_id TEXT NOT NULL,
    lineups_ok BOOLEAN NOT NULL,
    points INTEGER NOT NULL,
    clutch_points INTEGER NOT NULL,
    seconds_on INTEGER,
    points_for_on INTEGER,
    points_against_on INTEGER,
    off_poss_on INTEGER,
    def_poss_on INTEGER,
    seconds_off INTEGER,
    points_for_off INTEGER,
    points_against_off INTEGER,
    off_poss_off INTEGER,
    def_poss_off INTEGER,
    rebound_chances INTEGER,
    rebounds INTEGER,
    PRIMARY KEY (espn_event_id, team, espn_player_id)
);
CREATE INDEX IF NOT EXISTS idx_pbp_player_games_player ON pbp_player_games (team, player);
CREATE TABLE IF NOT EXISTS pbp_player_zones (
    espn_event_id TEXT NOT NULL,
    team TEXT NOT NULL,
    player TEXT NOT NULL,
    espn_player_id TEXT NOT NULL,
    zone TEXT NOT NULL,
    attempts INTEGER NOT NULL,
    makes INTEGER NOT NULL,
    assisted_makes INTEGER NOT NULL,
    PRIMARY KEY (espn_event_id, team, espn_player_id, zone)
);
CREATE TABLE IF NOT EXISTS pbp_pair_games (
    espn_event_id TEXT NOT NULL,
    team TEXT NOT NULL,
    player_a TEXT NOT NULL,
    player_b TEXT NOT NULL,
    espn_player_a TEXT NOT NULL,
    espn_player_b TEXT NOT NULL,
    seconds INTEGER NOT NULL,
    points_for INTEGER NOT NULL,
    points_against INTEGER NOT NULL,
    off_poss INTEGER NOT NULL,
    def_poss INTEGER NOT NULL,
    PRIMARY KEY (espn_event_id, team, espn_player_a, espn_player_b)
);
CREATE TABLE IF NOT EXISTS game_lines (
    espn_event_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    gameid TEXT,
    game_date DATE NOT NULL,
    spread DOUBLE PRECISION,
    total DOUBLE PRECISION,
    home_moneyline INTEGER,
    away_moneyline INTEGER,
    details TEXT,
    captured_pregame BOOLEAN NOT NULL DEFAULT FALSE,
    fetched_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (espn_event_id, provider)
);
CREATE INDEX IF NOT EXISTS idx_game_lines_date ON game_lines (game_date);
'''
CHILD_TABLES = ('pbp_player_games', 'pbp_player_zones', 'pbp_pair_games')


def install(connection):
    from utility.officials import ensure_schema as officials_schema
    with connection.cursor() as cursor:
        cursor.execute(SCHEMA)
    connection.commit()
    officials_schema(connection)


def _rows(connection, sql, params=()):
    with connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]


def _day(value):
    return str(value)[:10]


# ------------------------------------------------------------------ which games

def _eastern_day(scheduled_at):
    """The Eastern-time date of an ESPN tipoff timestamp, or None."""
    if not scheduled_at:
        return None
    from zoneinfo import ZoneInfo
    try:
        moment = datetime.fromisoformat(str(scheduled_at).replace('Z', '+00:00'))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(ZoneInfo('America/New_York')).date().isoformat()


def completed_games(connection, season=None, start=None, end=None):
    """Completed games with an ESPN event id, oldest first.

    Canonical box-score games are matched to their ESPN listing the way the
    assessment does (same date, unique team-pair match). ESPN finals with no
    box score yet use the event id as the game id.

    ESPN files games by Eastern date, but a game that moved can keep its old
    date while its tipoff time moves, so a listing also matches when its
    tipoff falls on the game's date in Eastern time. Listings hidden only
    because their schedule row moved to another date still count here.
    """
    def bounded(column):
        where, params = [], []
        for condition, value in (('season=%s', season), (f'{column}>=%s', start), (f'{column}<=%s', end)):
            if value:
                where.append(condition), params.append(value)
        return ' AND '.join(where) or 'TRUE', tuple(params)
    clause, params = bounded('date')
    games = _rows(connection, f'''SELECT gameid, date, season, away_team, home_team, away_points, home_points
        FROM display_games WHERE {clause} ORDER BY date, gameid''', params)
    clause, params = bounded('game_date')
    guarded = _rows(connection, "SELECT name FROM sqlite_master WHERE type='table' AND name='schedule_exclusions'")
    hidden = '''AND NOT EXISTS (SELECT 1 FROM schedule_exclusions x WHERE x.active AND x.source_url <> 'courtside:moved-date'
            AND x.game_date = b.game_date AND ((x.away_team = b.away_team AND x.home_team = b.home_team)
                OR (x.away_team = b.home_team AND x.home_team = b.away_team)))''' if guarded else ''
    listings = _rows(connection, f'''SELECT * FROM game_broadcasts b WHERE source='espn' AND {clause} {hidden}
        ORDER BY game_date, source_event_id''', params)
    mappings = _rows(connection, "SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type='team'")
    aliases = alias_index(mappings)
    by_day = {}
    for listing in listings:
        days = {_day(listing['game_date']), _eastern_day(listing.get('scheduled_at'))} - {None}
        for day in days:
            by_day.setdefault(day, []).append(listing)
    found, claimed = [], set()
    for game in games:
        day = _day(game['date'])
        matches = [row for row in by_day.get(day, [])
                   if pair_matches(game['away_team'], game['home_team'], row['away_team'], row['home_team'], aliases)]
        if len(matches) != 1 or game['away_points'] is None or game['home_points'] is None:
            continue
        listing = matches[0]
        if listing['source_event_id'] in claimed:
            continue
        claimed.add(listing['source_event_id'])
        found.append(dict(game, date=day, espn_event_id=str(listing['source_event_id']), listing=listing,
                          neutral_site=listing.get('neutral_site'), canonical=True))
    for listing in listings:
        event = str(listing['source_event_id'])
        if event in claimed or not listing.get('is_final') or listing.get('away_points') is None \
                or listing.get('home_points') is None:
            continue
        found.append(dict(gameid=event, date=_day(listing['game_date']), season=listing['season'],
                          away_team=listing['away_team'], home_team=listing['home_team'],
                          away_points=listing['away_points'], home_points=listing['home_points'],
                          espn_event_id=event, listing=listing, neutral_site=listing.get('neutral_site'), canonical=False))
    found.sort(key=lambda g: (g['date'], g['espn_event_id']))
    return found, mappings


def stored_state(connection):
    return {row['espn_event_id']: row for row in _rows(
        connection, 'SELECT espn_event_id, analytics_version, status, fetch_attempts FROM pbp_games')}


def needs_work(state):
    """``None`` means the game is done at the current version."""
    if not state or state['analytics_version'] != ANALYTICS_VERSION:
        return True
    if state['status'] == 'fetch_failed':
        return (state['fetch_attempts'] or 0) < MAX_FETCH_ATTEMPTS
    return False


# ------------------------------------------------------------------ fetching

class Fetcher:
    def __init__(self, per_minute=30, cache_dir=CACHE_DIR, get=None):
        self.limiter = RateLimiter(max_requests=per_minute, window_seconds=60)
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.session = None if get else requests.Session()
        self.get = get or self.session.get
        self.fetched = self.cached = 0

    def __call__(self, event):
        path = self.cache_dir / f'{event}.json.gz' if self.cache_dir else None
        if path and path.exists():
            try:
                self.cached += 1
                return json.loads(gzip.decompress(path.read_bytes())), None
            except (OSError, ValueError):
                path.unlink(missing_ok=True)
        self.limiter.acquire()
        payload, reason = fetch_summary(event, get=self.get, timeout=(5, 20))
        self.fetched += 1
        if payload is not None and path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(gzip.compress(json.dumps(payload, separators=(',', ':')).encode()))
        return payload, reason


# ------------------------------------------------------------------ one game

def _box_rows(connection, game, resolve):
    if not game['canonical']:
        return {}
    rows = _rows(connection, '''SELECT gameid, date, team, player, role, mp FROM players_box
        WHERE gameid=%s AND player <> 'School Totals' ''', (game['gameid'],))
    result = {game['away_team']: [], game['home_team']: []}
    for row in rows:
        team = resolve(row['team'])
        if team in result:
            result[team].append(dict(row, team=team, date=_day(row['date'])))
    return result


def inputs_for(game, sides, box):
    meta = {key: game.get(key) for key in ('gameid', 'date', 'season', 'away_team', 'home_team', 'away_points',
                                           'home_points', 'neutral_site', 'espn_event_id')}
    return dict(game=meta, espn_sides=sides, team_games={}, player_games=box, kenpom={}, styles={}, prediction=None)


def write_game(connection, game, aggregates=None, status=None, reason=None, attempts=0, now=None):
    now = now or datetime.now(timezone.utc)
    event = game['espn_event_id']
    summary = (aggregates or {}).get('game') or {}
    status = status or summary.get('status')
    with connection.cursor() as cursor:
        for table in CHILD_TABLES:
            cursor.execute(f'DELETE FROM {table} WHERE espn_event_id=%s', (event,))
        cursor.execute('DELETE FROM pbp_games WHERE espn_event_id=%s', (event,))
        cursor.execute('''INSERT INTO pbp_games (espn_event_id, gameid, season, game_date, away_team, home_team,
                analytics_version, status, reason, fetch_attempts, flags, away_lineups_ok, home_lineups_ok,
                possessions_ok, away_possessions, home_possessions, game_seconds, parsed_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)''',
                       (event, str(game['gameid']), game['season'], game['date'], game['away_team'], game['home_team'],
                        ANALYTICS_VERSION, status, reason, attempts, json.dumps(summary.get('flags') or []),
                        bool(summary.get('away_lineups_ok')), bool(summary.get('home_lineups_ok')),
                        bool(summary.get('possessions_ok')), summary.get('away_possessions'),
                        summary.get('home_possessions'), summary.get('game_seconds'), now))
        if aggregates:
            for table, columns, rows in (('pbp_player_games', PLAYER_COLUMNS, aggregates['players']),
                                         ('pbp_player_zones', ZONE_COLUMNS, aggregates['zones']),
                                         ('pbp_pair_games', PAIR_COLUMNS, aggregates['pairs'])):
                if rows:
                    marks = ', '.join(['%s'] * (len(columns) + 1))
                    cursor.executemany(f'INSERT INTO {table} (espn_event_id, {", ".join(columns)}) VALUES ({marks})',
                                       [(event, *(row.get(c) for c in columns)) for row in rows])
            write_lines(cursor, game, aggregates['lines'], captured_pregame=False, now=now)
    connection.commit()


def write_lines(cursor, game, lines, captured_pregame, now=None):
    """Upsert lines. A line captured pregame is never overwritten by a later
    fetch; a pregame capture may replace a postgame one."""
    now = now or datetime.now(timezone.utc)
    event = game['espn_event_id']
    for line in lines:
        cursor.execute('SELECT captured_pregame FROM game_lines WHERE espn_event_id=%s AND provider=%s',
                       (event, line['provider']))
        existing = cursor.fetchone()
        if existing is not None:
            if existing[0] and not captured_pregame:
                continue
            cursor.execute('DELETE FROM game_lines WHERE espn_event_id=%s AND provider=%s', (event, line['provider']))
        cursor.execute('''INSERT INTO game_lines (espn_event_id, provider, gameid, game_date, spread, total,
                home_moneyline, away_moneyline, details, captured_pregame, fetched_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)''',
                       (event, line['provider'], str(game['gameid']), game['date'], line.get('spread'), line.get('total'),
                        line.get('home_moneyline'), line.get('away_moneyline'), line.get('details'),
                        bool(captured_pregame), now))


def process(connection, game, fetch, mappings, resolve, previous=None):
    """Fetch, parse and store one game. Returns its status."""
    payload, reason = fetch(game['espn_event_id'])
    if payload is None:
        attempts = ((previous or {}).get('fetch_attempts') or 0) + 1 \
            if (previous or {}).get('analytics_version') == ANALYTICS_VERSION else 1
        write_game(connection, game, status='fetch_failed', reason=reason, attempts=attempts)
        return 'fetch_failed'
    mapped = map_sides(payload, game['away_team'], game['home_team'], mappings, game.get('listing'))
    if not mapped:
        write_game(connection, game, status='unmapped', reason='ESPN teams could not be matched to this game')
        return 'unmapped'
    aggregates = game_aggregates(payload, inputs_for(game, mapped['ids'], _box_rows(connection, game, resolve)))
    write_game(connection, game, aggregates)
    from utility import officials  # The same summary names the officials; record them without another fetch.
    officials.store(connection, game, officials.extract(payload, mapped['ids'], game['away_team'], game['home_team']))
    return aggregates['game']['status']


# ------------------------------------------------------------------ CLI

def run(connection, season=None, start=None, end=None, max_games=None, fetch=None, log=print):
    from utility.game_assessment_context import _resolver
    install(connection)
    games, mappings = completed_games(connection, season, start, end)
    state = stored_state(connection)
    pending = [g for g in games if needs_work(state.get(g['espn_event_id']))]
    todo = pending[:max_games] if max_games else pending
    log(f'{len(games)} completed games with an ESPN event id; {len(games) - len(pending)} already at '
        f'{ANALYTICS_VERSION}; processing {len(todo)} of {len(pending)} pending.')
    fetch = fetch or Fetcher()
    resolvers, counts, started = {}, {}, time.monotonic()
    for number, game in enumerate(todo, 1):
        resolve = resolvers.get(game['season']) or resolvers.setdefault(game['season'], _resolver(connection, game['season']))
        try:
            status = process(connection, game, fetch, mappings, resolve, state.get(game['espn_event_id']))
        except Exception as error:  # One bad game must not stop the backfill.
            connection.rollback()
            status = 'error'
            log(f'  error on {game["espn_event_id"]}: {type(error).__name__}: {error}')
        counts[status] = counts.get(status, 0) + 1
        if number == 1 or number % 25 == 0 or number == len(todo) or status not in ('ok',):
            elapsed = time.monotonic() - started
            log(f'[{number}/{len(todo)}] {game["date"]} {game["away_team"]} at {game["home_team"]} '
                f'({game["espn_event_id"]}): {status} · {elapsed / 60:.1f} min elapsed')
    remaining = len(pending) - len(todo) + counts.get('error', 0)
    return dict(total=len(games), processed=len(todo), remaining=remaining, counts=counts,
                fetched=getattr(fetch, 'fetched', None), cached=getattr(fetch, 'cached', None))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--season', help='Season label (YYYY-YY); defaults to the current season unless dates are given')
    parser.add_argument('--start-date', type=date.fromisoformat)
    parser.add_argument('--end-date', type=date.fromisoformat)
    parser.add_argument('--max-games', type=int, help='Process at most this many pending games (oldest first)')
    parser.add_argument('--per-minute', type=int, default=30, help='ESPN requests per minute (default 30)')
    parser.add_argument('--no-cache', action='store_true', help=f'Do not read or write raw payloads in {CACHE_DIR}')
    args = parser.parse_args(argv)
    if args.start_date and args.end_date and args.end_date < args.start_date:
        parser.error('--end-date must be on or after --start-date')
    if args.max_games is not None and args.max_games < 1:
        parser.error('--max-games must be at least 1')
    season = args.season or (None if args.start_date or args.end_date else get_season(arizona_today()))
    load_dotenv()
    fetch = Fetcher(per_minute=args.per_minute, cache_dir=None if args.no_cache else CACHE_DIR)
    with get_db_connection() as connection:
        result = run(connection, season, args.start_date, args.end_date, args.max_games, fetch)
    counts = ', '.join(f'{k} {v}' for k, v in sorted(result['counts'].items())) or 'nothing to do'
    line = (f'Processed {result["processed"]} games ({counts}); {result["fetched"]} fetched, {result["cached"]} from cache; '
            f'{result["remaining"]} still pending.')
    print(line, flush=True)
    summary = os.getenv('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a') as handle:
            handle.write(f'### Play-by-play backfill ({season or "date range"})\n\n{line}\n\n'
                         + ('Run the workflow again to continue.\n' if result['remaining'] else 'The range is complete.\n'))


if __name__ == '__main__':
    main()
