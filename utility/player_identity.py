"""Conservative, roster-scoped nickname resolution."""
import re
import unicodedata

NICKNAMES = {
    'cam': 'cameron', 'mike': 'michael', 'matt': 'matthew',
    'chris': 'christopher', 'alex': 'alexander', 'ben': 'benjamin',
    'joe': 'joseph', 'josh': 'joshua', 'nick': 'nicholas',
    'sam': 'samuel', 'dan': 'daniel', 'zach': 'zachary',
}


def identity_key(name):
    name = ''.join(c for c in unicodedata.normalize('NFKD', name or '') if not unicodedata.combining(c))
    parts = re.sub(r'[^a-z0-9 ]', '', name.lower()).split()
    if parts:
        parts[0] = NICKNAMES.get(parts[0], parts[0])
    return tuple(parts)


def roster_resolver(roster):
    candidates = {}
    exact = set()
    for season, team, player in roster:
        exact.add((season, team, player))
        candidates.setdefault((season, team, identity_key(player)), set()).add(player)

    def resolve(player, team, season):
        if (season, team, player) in exact:
            return player
        matches = candidates.get((season, team, identity_key(player)), set())
        return next(iter(matches)) if len(matches) == 1 else player
    return resolve
