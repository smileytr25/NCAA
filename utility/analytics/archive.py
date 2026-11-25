"""The Analytics booklet archive: every game's Analytics page, saved for the season.

    python -m utility.analytics.archive build --season 2026-27 [--max-games 500] [--rebuild]
    python -m utility.analytics.archive status --season 2026-27

Pages live in ``.local/analytics.sqlite`` (git-ignored, about 30 KB per game
compressed). They are regenerable from the database and the ESPN cache, so the
file is a local cache, not published data. Two writers:

* every Pivot report saves the page it was written from (``save_from_context``);
* ``build`` makes pages for every completed game with an ESPN event id, oldest
  first, reusing ``.local/espn`` payloads from the play-by-play backfill. It is
  resumable: pages already at the current analytics version are skipped.

Booklet rule: each game belongs to exactly one team chapter, the home team's
(for neutral sites, the side listed as home). The other team's chapter shows a
cross-reference instead of repeating the page.
"""
import argparse
from contextlib import closing
import gzip
import json
import os
from pathlib import Path
import sqlite3
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATH = ROOT / '.local/analytics.sqlite'

SCHEMA = '''
CREATE TABLE IF NOT EXISTS analytics_pages (
    gameid TEXT PRIMARY KEY,
    season TEXT NOT NULL,
    game_date TEXT NOT NULL,
    away_team TEXT NOT NULL,
    home_team TEXT NOT NULL,
    away_points INTEGER,
    home_points INTEGER,
    neutral_site INTEGER,
    chapter_team TEXT NOT NULL,
    analytics_version TEXT NOT NULL,
    store_gz BLOB NOT NULL,
    built_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_analytics_pages_season ON analytics_pages (season, game_date);
CREATE INDEX IF NOT EXISTS idx_analytics_pages_teams ON analytics_pages (season, away_team, home_team);
'''


def path():
    return Path(os.getenv('NCAA_ANALYTICS_PATH') or DEFAULT_PATH)


def connect(target=None):
    target = Path(target or path())
    target.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(target, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    return connection


def team_key(name):
    """Spelling-proof key for D-I membership: "Sacramento St." = "Sacramento State", "UT–Martin" = "UT Martin"."""
    import re
    key = re.sub(r"[.'’()]", '', str(name).lower())
    key = re.sub(r'[\s\-–—&/]+', ' ', key.replace('&', ' and ')).strip()
    return re.sub(r'(?<=\S) st(?= |$)', ' state', key)  # "Cal St. X" = "Cal State X"; "St. John's" keeps its St.


def chapter_team(away_team, home_team):
    """The one chapter a game belongs to: the home side."""
    return home_team


def save(connection, game, store):
    """Insert or replace one game's page. ``game`` needs gameid, season, date and both teams."""
    away, home = game['away_team'], game['home_team']
    final = store.get('final') or {}
    # One page per game: an ESPN-only page is replaced once the box-score page arrives.
    connection.execute('''DELETE FROM analytics_pages WHERE game_date=? AND gameid<>? AND
        ((away_team=? AND home_team=?) OR (away_team=? AND home_team=?))''',
                       (str(game['date'])[:10], str(game['gameid']), away, home, home, away))
    connection.execute('''INSERT INTO analytics_pages (gameid, season, game_date, away_team, home_team, away_points,
            home_points, neutral_site, chapter_team, analytics_version, store_gz, built_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT (gameid) DO UPDATE SET season=excluded.season, game_date=excluded.game_date,
            away_team=excluded.away_team, home_team=excluded.home_team, away_points=excluded.away_points,
            home_points=excluded.home_points, neutral_site=excluded.neutral_site, chapter_team=excluded.chapter_team,
            analytics_version=excluded.analytics_version, store_gz=excluded.store_gz, built_at=excluded.built_at''',
                       (str(game['gameid']), game['season'], str(game['date'])[:10], away, home,
                        game.get('away_points', final.get(away)), game.get('home_points', final.get(home)),
                        None if game.get('neutral_site') is None else int(bool(game['neutral_site'])),
                        chapter_team(away, home), store.get('analytics_version') or '',
                        gzip.compress(json.dumps(store, separators=(',', ':'), allow_nan=False).encode()),
                        datetime.now(timezone.utc).isoformat(timespec='seconds')))
    connection.commit()


def save_from_context(context, target=None):
    """Save the page a Pivot report was written from. Never raises: a report must not fail over its archive copy."""
    store = (context or {}).get('analytics')
    if not store or not store.get('metrics'):
        return False
    try:
        with closing(connect(target)) as connection:
            save(connection, dict(context['game']), store)
        return True
    except Exception:  # noqa: BLE001 - archiving is best effort
        import logging
        logging.getLogger(__name__).exception('Could not archive the Analytics page for %s', context['game'].get('gameid'))
        return False


def page(connection, gameid):
    row = connection.execute('SELECT * FROM analytics_pages WHERE gameid=?', (str(gameid),)).fetchone()
    if not row:
        return None
    return dict({key: row[key] for key in row.keys() if key != 'store_gz'},
                store=json.loads(gzip.decompress(row['store_gz'])))


def index(connection, season, division_one=None, resolve=None):
    """Booklet table of contents: one chapter per team, chronological, each game owned by one chapter.

    ``division_one`` (a set of team names) limits chapters to D-I teams. A game
    a D-I team played at a non-D-I school then belongs to the D-I team, so no
    page is left without a chapter. Non-D-I opponents still appear inside
    chapters as opponents.
    """
    rows = connection.execute('''SELECT gameid, game_date, away_team, home_team, away_points, home_points,
            neutral_site, chapter_team FROM analytics_pages WHERE season=? ORDER BY game_date, gameid''', (season,)).fetchall()
    resolve = resolve or (lambda name: name)
    rows = [dict(row, away_team=resolve(row['away_team']), home_team=resolve(row['home_team']),
                 chapter_team=resolve(row['chapter_team'])) for row in rows]
    # Earlier builds could save a game under ESPN's names and again under ours: keep one per matchup and date.
    unique = {}
    for row in rows:
        unique.setdefault((row['game_date'], frozenset((row['away_team'], row['home_team']))), row)
    rows = list(unique.values())
    chapters = {}
    keys = None if division_one is None else {team_key(team) for team in division_one}
    def chaptered(team):
        return keys is None or team_key(team) in keys
    for row in rows:
        owner = row['chapter_team'] if chaptered(row['chapter_team']) else \
            next((team for team in (row['home_team'], row['away_team']) if chaptered(team)), None)
        if owner is None:
            continue  # Neither team is D-I.
        for team, opponent, side in ((row['away_team'], row['home_team'], 'away'), (row['home_team'], row['away_team'], 'home')):
            if not chaptered(team):
                continue
            mine, theirs = (row['away_points'], row['home_points']) if side == 'away' else (row['home_points'], row['away_points'])
            result = None if mine is None or theirs is None else ('W' if mine > theirs else 'L')
            chapter = chapters.setdefault(team, dict(team=team, wins=0, losses=0, games=[]))
            if result:
                chapter['wins' if result == 'W' else 'losses'] += 1
            chapter['games'].append(dict(
                gameid=row['gameid'], date=row['game_date'], opponent=opponent,
                venue='neutral' if row['neutral_site'] else side, result=result, score=f'{mine}-{theirs}' if result else None,
                owner=owner, here=owner == team))
    return dict(season=season, pages=len(rows), chapters=sorted(chapters.values(), key=lambda chapter: chapter['team']))


def _mean(values):
    values = [value for value in values if value is not None]
    return round(sum(values) / len(values), 1) if values else None


def team_summary(connection, season, team):
    """Season summary for one chapter, from every saved page the team played in (owned or not)."""
    rows = connection.execute('''SELECT store_gz FROM analytics_pages WHERE season=? AND (away_team=? OR home_team=?)
        ORDER BY game_date''', (season, team, team)).fetchall()
    games, factors, ppp, players, onoff, opponent_ranks = 0, {}, [], {}, {}, []
    for row in rows:
        store = json.loads(gzip.decompress(row['store_gz']))
        tables = store.get('tables') or {}
        mine = (tables.get('teams') or {}).get(team) or {}
        if not mine:
            continue
        games += 1
        resume = next((m for m in store.get('metrics') or [] if m.get('group') == 'resume.opponent' and m.get('team') == team), None)
        if resume and (resume.get('value') or {}).get('opponent_rank'):
            opponent_ranks.append(resume['value']['opponent_rank'])
        for key in ('efg', 'tov', 'orb', 'ftr'):
            factors.setdefault(key, []).append(mine.get(key))
        if mine.get('points') is not None and mine.get('possessions'):
            ppp.append(mine['points'] / mine['possessions'])
        for line in (tables.get('players') or {}).get(team) or []:
            entry = players.setdefault(line['player'], dict(player=line['player'], games=0, minutes=[], points=[], game_score=[]))
            entry['games'] += 1
            entry['minutes'].append(line.get('minutes'))
            entry['points'].append(line.get('points'))
            entry['game_score'].append(line.get('game_score'))
        for line in ((tables.get('lineups') or {}).get(team) or {}).get('onoff') or []:
            entry = onoff.setdefault(line['player'], dict(player=line['player'], minutes=0.0, plus_minus=0))
            entry['minutes'] += (line.get('on') or {}).get('minutes') or 0
            entry['plus_minus'] += (line.get('on') or {}).get('plus_minus') or 0
    leaders = sorted((dict(player=p['player'], games=p['games'], minutes=_mean(p['minutes']), points=_mean(p['points']),
                           game_score=_mean(p['game_score'])) for p in players.values() if p['games']),
                     key=lambda p: -(p['game_score'] or -99))[:8]
    impact = sorted((dict(player=p['player'], minutes=round(p['minutes'], 1), plus_minus=p['plus_minus'],
                          per_40=round(40 * p['plus_minus'] / p['minutes'], 1)) for p in onoff.values() if p['minutes'] >= 40),
                    key=lambda p: -p['per_40'])[:6]
    return dict(team=team, season=season, games=games, factors={key: _mean(values) for key, values in factors.items()},
                ppp=round(sum(ppp) / len(ppp), 2) if ppp else None, leaders=leaders, impact=impact,
                opponent_rank=dict(average=_mean(opponent_ranks), games=len(opponent_ranks)) if opponent_ranks else None)


def division_one_teams(connection, season):
    """D-I teams this season, in our team names: conference membership plus the
    latest KenPom snapshot, so a typo or gap in one list (2026-27 has
    "Sacremento State" and no Southern) does not drop a team."""
    from utility.game_assessment_context import _resolver
    resolve = _resolver(connection, season)
    with connection.cursor() as cursor:
        cursor.execute('SELECT team FROM conferences WHERE season=%s', (season,))
        teams = {resolve(row[0]) for row in cursor.fetchall()}
        cursor.execute('''SELECT team FROM kenpom_rankings WHERE season=%s AND ranking_date=(
            SELECT MAX(ranking_date) FROM kenpom_rankings WHERE season=%s)''', (season, season))
        teams |= {resolve(row[0]) for row in cursor.fetchall()}
    return teams


# KenPom names the generic rules cannot reach safely (dropping "State" would match Kansas State to Kansas).
KENPOM_NAMES = {'Southeast Missouri State': 'Southeast Missouri'}


def latest_kenpom(connection, season, team):
    """The team's most recent KenPom snapshot this season (main database), or None.

    KenPom spells many schools differently ("Kansas St.", "East Tennessee St."),
    so the match tries, in order: the app's name mapping, the spelling-proof
    key, then the app's fuzzy team matcher with its alias list.
    """
    from utility.game_assessment_context import _mappings, _resolver
    from utility.game_broadcasts import alias_index, names_match
    resolve = _resolver(connection, season)
    with connection.cursor() as cursor:
        cursor.execute('''SELECT * FROM kenpom_rankings WHERE season=%s AND ranking_date=(
            SELECT MAX(ranking_date) FROM kenpom_rankings WHERE season=%s)''', (season, season))
        columns = [column[0] for column in cursor.description]
        rows = [dict(zip(columns, values)) for values in cursor.fetchall()]
    aliases = alias_index(_mappings(connection))
    team = KENPOM_NAMES.get(team, team)
    tests = (lambda row: resolve(row['team']) == team,
             lambda row: team_key(resolve(row['team'])) == team_key(team) or team_key(row['team']) == team_key(team),
             lambda row: names_match(row['team'], team, aliases))
    for test in tests:
        found = [row for row in rows if test(row)]
        if len(found) == 1:  # Never guess between two schools.
            row = found[0]
            number = lambda key: None if row.get(key) is None else float(row[key])  # noqa: E731
            return dict(date=str(row['ranking_date'])[:10], rank=row['kenpom_rank'], off_rank=row['off_rating_rank'],
                        def_rank=row['def_rating_rank'], sos_rank=row.get('sos_net_rating_rank'),
                        net=number('net_rating'), off=number('off_rating'), defense=number('def_rating'),
                        tempo=number('tempo'), tempo_rank=row.get('tempo_rank'), luck=number('luck'),
                        conference=row.get('conference'), record=row.get('record'))
    return None


def kenpom_ranks(connection, season):
    """``{team_key(our name): current KenPom rank}`` from the latest snapshot, for résumé tiers."""
    from utility.game_assessment_context import _resolver
    resolve = _resolver(connection, season)
    with connection.cursor() as cursor:
        cursor.execute('''SELECT team, kenpom_rank FROM kenpom_rankings WHERE season=%s AND ranking_date=(
            SELECT MAX(ranking_date) FROM kenpom_rankings WHERE season=%s)''', (season, season))
        rows = cursor.fetchall()
    reverse = {kenpom: ours for ours, kenpom in KENPOM_NAMES.items()}
    ranks = {}
    for team, rank in rows:
        for name in {team, resolve(team), reverse.get(team, team)}:
            ranks.setdefault(team_key(name), rank)
    return ranks


# ------------------------------------------------------------------ backfill

def build(season, max_games=None, rebuild=False, per_minute=30, log=print, target=None):
    """Build pages for every completed game this season that lacks one at the current version."""
    from scraper.pbp_backfill import CACHE_DIR, Fetcher, completed_games
    from utility.analytics.__main__ import load
    from utility.analytics.store import ANALYTICS_VERSION, build_store
    from utility.db import get_db_connection

    with closing(get_db_connection()) as db:
        games, _ = completed_games(db, season=season)
    fetch = Fetcher(per_minute=per_minute, cache_dir=CACHE_DIR)
    built = skipped = failed = 0
    with closing(connect(target)) as connection:
        current = {row['gameid'] for row in connection.execute(
            'SELECT gameid FROM analytics_pages WHERE season=? AND analytics_version=?', (season, ANALYTICS_VERSION))}
        for game in games:
            if max_games and built >= max_games:
                break
            if not rebuild and str(game['gameid']) in current:
                skipped += 1
                continue
            try:
                payload, inputs = load(game['gameid'], fetch=fetch, event=game.get('espn_event_id'))
                store = build_store(payload, inputs)
            except (SystemExit, Exception) as error:  # noqa: BLE001 - one bad game never stops the run
                failed += 1
                log(f"  skipped {game['date']} {game['away_team']} at {game['home_team']}: {error}")
                continue
            canonical = inputs['game']  # Our team names and game id, not ESPN's.
            save(connection, dict(game, gameid=canonical['gameid'], away_team=canonical['away_team'],
                                  home_team=canonical['home_team'], season=game['season'] or season), store)
            built += 1
            if built % 25 == 0:
                log(f'  {built} pages built ({fetch.fetched} fetched, {fetch.cached} from cache)')
    log(f'Done: {built} built, {skipped} already current, {failed} unavailable.')
    return dict(built=built, skipped=skipped, failed=failed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    make = sub.add_parser('build', help='Build Analytics pages for completed games')
    make.add_argument('--season', required=True)
    make.add_argument('--max-games', type=int)
    make.add_argument('--rebuild', action='store_true', help='Rebuild pages already at the current version')
    make.add_argument('--per-minute', type=int, default=30, help='ESPN requests per minute for uncached games')
    status = sub.add_parser('status', help='How many pages are saved')
    status.add_argument('--season', required=True)
    args = parser.parse_args(argv)
    from dotenv import load_dotenv
    load_dotenv()
    if args.command == 'build':
        build(args.season, args.max_games, args.rebuild, args.per_minute)
    else:
        from utility.db import get_db_connection
        from utility.game_assessment_context import _resolver
        with closing(get_db_connection()) as db:
            division_one, resolve = division_one_teams(db, args.season), _resolver(db, args.season)
        with closing(connect()) as connection:
            booklet = index(connection, args.season, division_one, resolve)
        print(f"{args.season}: {booklet['pages']} pages, {len(booklet['chapters'])} D-I team chapters, in {path()}")


if __name__ == '__main__':
    main()
