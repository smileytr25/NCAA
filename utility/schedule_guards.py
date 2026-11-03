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


def install_schedule_guards(connection):
    with connection.cursor() as cursor:
        # The broadcast base table may not exist on a newly initialized site.
        for filename in ('20261101_game_broadcasts.sql', '20261101_espn_final_scores.sql',
                         '20261103_espn_live_scores.sql', '20261104_espn_venues.sql'):
            cursor.execute((ROOT / 'migrations' / filename).read_text())
        cursor.execute((ROOT / 'migrations/20261106_schedule_guards.sql').read_text())
        for correction in CORRECTIONS:
            record_exclusion(cursor, correction, correction['reason'], correction['source_url'], correction['details'])
            if correction.get('replacement_away_team'):
                upsert_fixture(cursor, dict(date=correction['date'], away_team=correction['replacement_away_team'],
                                            home_team=correction['replacement_home_team']))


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
