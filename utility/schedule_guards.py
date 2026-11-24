"""Evidence-backed schedule exclusions; raw source rows are never deleted."""
import json
from pathlib import Path

from psycopg2.extras import Json
from utility.game_broadcasts import names_match, pair_matches
from utility.util import get_season

ROOT = Path(__file__).resolve().parents[1]
CORRECTIONS = json.loads((ROOT / 'scraper/data/schedule_corrections.json').read_text())


def fixture_id(day, away, home):
    return f'{str(day)[:10]}-{away}-vs-{home}-m'


def record_exclusion(cursor, game, reason, source_url, details, evidence=None):
    cursor.execute('''INSERT INTO schedule_exclusions
        (game_date,gameid,away_team,home_team,reason,source_url,details,evidence)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING''',
        (game['date'], game.get('gameid') or fixture_id(game['date'], game['away_team'], game['home_team']),
         game['away_team'], game['home_team'], reason, source_url, details, Json(evidence or {})))


def upsert_fixture(cursor, game):
    day, away, home = game['date'], game['away_team'], game['home_team']
    gameid = game.get('gameid') or fixture_id(day, away, home)
    for team, opponent, location in [(away, home, 'away'), (home, away, 'home')]:
        cursor.execute('''INSERT INTO schedule (season,gameid,date,team,opponent,location)
            VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (season,gameid,team) DO NOTHING''',
            (get_season(day), gameid, day, team, opponent, location))
    return dict(game, gameid=gameid, season=get_season(day))


def apply_schedule_corrections(connection):
    """Record the confirmed source corrections (idempotent). Tables and views come from the snapshot."""
    with connection.cursor() as cursor:
        for correction in CORRECTIONS:
            record_exclusion(cursor, correction, correction['reason'], correction['source_url'], correction['details'])
            if correction.get('replacement_away_team'):
                upsert_fixture(cursor, dict(date=correction['date'], away_team=correction['replacement_away_team'],
                                            home_team=correction['replacement_home_team']))
    try:
        retire_moved_games(connection)
    except Exception:  # noqa: BLE001 - a date check never blocks startup or a scrape
        import logging
        logging.getLogger(__name__).exception('Could not check for games that moved to another date')


# ------------------------------------------------------------------ games that moved to another date

MOVE_WINDOW_DAYS = 2
MOVED_SOURCE = 'courtside:moved-date'


def _days_apart(a, b):
    from datetime import date as _date
    return abs((_date.fromisoformat(str(a)[:10]) - _date.fromisoformat(str(b)[:10])).days)


def moved_games(scheduled, finals, listings, aliases=None, today=None):
    """Decide which schedule rows moved to another date.

    ``scheduled``: one dict per scheduled game (date, gameid, away_team, home_team).
    ``finals``: games with a final result (date, away_team, home_team).
    ``listings``: ESPN listings for upcoming games (date, away_team, home_team).

    Returns ``(retire, add)``: schedule rows to retire, each with ``moved_to``,
    and fixtures to add on the new date. A row only moves when the same pair
    has a final (or an ESPN listing) within two days on a different date and
    nothing for that pair on the scheduled date itself, so rematches and
    doubleheaders on the scheduled date are never touched. A past date with no
    stored results at all has not been scraped yet, so its rows wait: a game
    there may simply be missing, not moved.
    """
    aliases = aliases or {}
    scraped = {str(final['date'])[:10] for final in finals}
    today = str(today or '9999-12-31')[:10]

    def same(a, b):
        return pair_matches(a['away_team'], a['home_team'], b['away_team'], b['home_team'], aliases)

    def on(rows, row, day):
        return [other for other in rows if str(other['date'])[:10] == str(day)[:10] and same(row, other)]

    retire, add, seen = [], [], set()
    for row in scheduled:
        day = str(row['date'])[:10]
        if on(finals, row, day) or on(listings, row, day):
            continue  # Played or listed on its own date.
        if day < today and day not in scraped:
            continue  # A scrape gap: missing, not moved.
        for source, rows in (('final', finals), ('espn', listings)):
            nearby = sorted({str(other['date'])[:10] for other in rows if same(row, other) and str(other['date'])[:10] != day
                             and _days_apart(other['date'], day) <= MOVE_WINDOW_DAYS})
            if len(nearby) != 1:
                continue  # None, or ambiguous: leave it alone.
            moved_to = nearby[0]
            retire.append(dict(row, moved_to=moved_to, evidence=source))
            if source == 'espn' and not on(scheduled, row, moved_to):
                key = (moved_to, row['away_team'], row['home_team'])
                if key not in seen:
                    seen.add(key)
                    add.append(dict(date=moved_to, away_team=row['away_team'], home_team=row['home_team']))
            break
    return retire, add


def retire_moved_games(connection, season=None):
    """Move games whose date changed: retire the stale schedule row (reason
    'superseded') and, for upcoming games, add the fixture on ESPN's date.
    Idempotent; raw schedule rows are never deleted."""
    from psycopg2.extras import RealDictCursor
    from utility.util import arizona_today
    from datetime import timedelta
    season = season or get_season(arizona_today())
    with connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute("""SELECT gameid, date, team, opponent, location FROM display_schedule
            WHERE season=%s AND team < opponent""", (season,))
        scheduled = []
        for row in cursor.fetchall():
            home_side = row['location'] == 'home'
            scheduled.append(dict(gameid=row['gameid'], date=str(row['date'])[:10],
                                  away_team=row['opponent'] if home_side else row['team'],
                                  home_team=row['team'] if home_side else row['opponent']))
        cursor.execute('SELECT date, away_team, home_team FROM display_games WHERE season=%s', (season,))
        finals = [dict(r, date=str(r['date'])[:10]) for r in cursor.fetchall()]
        cursor.execute("""SELECT game_date AS date, away_team, home_team FROM display_broadcasts
            WHERE source='espn' AND season=%s AND COALESCE(is_final, FALSE) = FALSE AND game_date >= %s""",
                       (season, str(arizona_today() - timedelta(days=1))))
        listings = [dict(r, date=str(r['date'])[:10]) for r in cursor.fetchall()]
        retire, add = moved_games(scheduled, finals, listings, today=arizona_today())
        # Self-heal: a result that later appears on a retired date restores that date.
        cursor.execute("""UPDATE schedule_exclusions SET active = FALSE WHERE source_url = %s AND active AND EXISTS (
            SELECT 1 FROM games g WHERE g.date = schedule_exclusions.game_date AND (
                (g.away_team = schedule_exclusions.away_team AND g.home_team = schedule_exclusions.home_team)
                OR (g.away_team = schedule_exclusions.home_team AND g.home_team = schedule_exclusions.away_team)))""",
                       (MOVED_SOURCE,))
        for fixture in add:
            upsert_fixture(cursor, fixture)
        for row in retire:
            record_exclusion(cursor, row, 'superseded', MOVED_SOURCE,
                             f"Played on {row['moved_to']}, not the scheduled {row['date']}" if row['evidence'] == 'final'
                             else f"ESPN lists this game on {row['moved_to']}, not the scheduled {row['date']}",
                             dict(moved_to=row['moved_to'], evidence=row['evidence']))
    return dict(retired=len(retire), added=len(add))


def normalize_fixture(day, away, home):
    """Scoped source corrections, never a global alias between different schools."""
    for rule in CORRECTIONS:
        if str(day)[:10] != rule['date']:
            continue
        if pair_matches(away, home, rule['away_team'], rule['home_team'], {}):
            return None
        aliases = rule.get('replacement_away_aliases', [])
        if home == rule.get('replacement_home_team') and away in aliases:
            away = rule['replacement_away_team']
        elif away == rule.get('replacement_home_team') and home in aliases:
            home = rule['replacement_away_team']
    return away, home


def corroborated_replacements(existing, fresh, espn_pairs, aliases, completed=()):
    """Only replace a unique slot when refreshed SR and ESPN agree on both teams.

    Missing ESPN coverage, a one-team match alone, empty/truncated source pages,
    known finals and ambiguous doubleheaders cannot retire a stored game.
    """
    if not fresh or len(fresh) < .8 * len(existing):
        return []
    def same(a, b):
        return pair_matches(a['away_team'], a['home_team'], b['away_team'], b['home_team'], aliases)
    def has(game, team):
        return names_match(game['away_team'], team, aliases) or names_match(game['home_team'], team, aliases)
    result = []
    for old in existing:
        if any(same(old, new) for new in fresh) or any(same(old, final) for final in completed):
            continue
        candidates = []
        for new in fresh:
            shared = [team for team in (old['away_team'], old['home_team']) if has(new, team)]
            if len(shared) != 1 or not any(same(new, event) for event in espn_pairs):
                continue
            anchor = shared[0]
            if sum(has(g, anchor) for g in existing) == 1 and sum(has(g, anchor) for g in fresh) == 1:
                candidates.append(new)
        if len(candidates) == 1:
            result.append((old, candidates[0]))
    return result
