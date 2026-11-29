"""Team colors for every team Courtside knows: our team name -> ESPN's primary and secondary colors.

The colors come from the frontend's ESPN team catalog (``frontend/src/data/teamThemes.json``). Our names (Sports
Reference spellings) are matched to ESPN's through the same name mappings the scoreboard uses, plus a few
spellings the mappings don't cover. The frontend picks a readable, distinct pair for each matchup
(``frontend/src/lib/matchupColors.js``).
"""
import json
import time
from pathlib import Path

from utility.game_broadcasts import alias_index, name_key

CATALOG = Path(__file__).resolve().parents[1] / 'frontend/src/data/teamThemes.json'
# Our spelling -> ESPN's, for teams the name mappings don't link.
EXTRA = {
    'American': 'American University', 'Cal St. Bakersfield': 'Cal State Bakersfield',
    'Cal St. Fullerton': 'Cal State Fullerton', 'Louisiana Monroe': 'UL Monroe', 'Louisiana-Monroe': 'UL Monroe',
    'Miami (FL)': 'Miami', 'Miami FL': 'Miami', 'Southeast Missouri': 'Southeast Missouri State',
    'Southeastern Louisiana': 'SE Louisiana',
}
TTL = 3600
_cache = {}


def catalog(path=CATALOG):
    return json.loads(Path(path).read_text())['teams']


def match(names, mappings, teams):
    """``{our name: {primary, secondary, espn_id}}`` for every name that matches an ESPN catalog team."""
    aliases = alias_index(mappings)
    by_key = {}
    for team in teams:
        key = name_key(team['name'])
        for alias in {key, *aliases.get(key, set())}:
            by_key.setdefault(alias, team)
    extra = {name_key(ours): name_key(espn) for ours, espn in EXTRA.items()}
    out = {}
    for name in names:
        key = name_key(name)
        found = by_key.get(key) or by_key.get(extra.get(key, '')) \
            or next((by_key[alias] for alias in aliases.get(key, set()) if alias in by_key), None)
        if found:
            out[name] = dict(primary=found['primary'], secondary=found['secondary'], espn_id=found['id'])
    return out


def team_colors(connection, rows):
    """Cached for an hour: ``rows`` returns the team names to cover (called only on a cache miss)."""
    hit = _cache.get('all')
    if hit and time.monotonic() - hit[0] < TTL:
        return hit[1]
    from utility.game_assessment_context import _mappings
    result = match(rows(), _mappings(connection), catalog())
    _cache['all'] = (time.monotonic(), result)
    return result
