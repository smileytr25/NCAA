"""Conservative, roster-scoped nickname resolution."""
import re
import unicodedata

NICKNAMES = {
    'cam': 'cameron', 'mike': 'michael', 'matt': 'matthew',
    'chris': 'christopher', 'alex': 'alexander', 'ben': 'benjamin',
    'joe': 'joseph', 'josh': 'joshua', 'nick': 'nicholas',
    'sam': 'samuel', 'dan': 'daniel', 'zach': 'zachary',
}


# UTF-8 names decoded as Latin-1 or cp1252 ("Å½ugiÄ" for "Žugić"). A lead byte
# shows up as one of U+00C2-U+00DF and each continuation byte (0x80-0xBF) as its
# Latin-1 or cp1252 character.
_CP1252 = {bytes([b]).decode('cp1252'): b for b in range(0x80, 0xA0) if b not in (0x81, 0x8D, 0x8F, 0x90, 0x9D)}
_CONTINUATION = {**{chr(b): b for b in range(0x80, 0xC0)}, **_CP1252}
# Continuation characters that NFKC later rewrote ("½" -> "1⁄2", "º" -> "o",
# NBSP -> space, which strip() may then remove at the end of a name).
_NFKC_ARTIFACTS = {'1\u20442': 0xBD, '1\u20444': 0xBC, '3\u20444': 0xBE, ' \u0308': 0xA8, ' \u0301': 0xB4,
                   ' \u0327': 0xB8, ' \u0304': 0xAF, '\u03bc': 0xB5, 'o': 0xBA, 'a': 0xAA,
                   '1': 0xB9, '2': 0xB2, '3': 0xB3, ' ': 0xA0, '': 0xA0}
_MOJIBAKE = re.compile('([\u00c2-\u00df])(' + '|'.join(
    [re.escape(c) for c in sorted(_CONTINUATION)] + [re.escape(a) for a in _NFKC_ARTIFACTS if a]) + '|$)')


def repair_mojibake(name):
    """Undo UTF-8 text that was decoded as Latin-1/cp1252, including after NFKC."""
    if not name or not re.search('[\u00c2-\u00df]', name):
        return name

    def fix(match):
        lead, tail = match.group(1), match.group(2)
        byte = _CONTINUATION.get(tail, _NFKC_ARTIFACTS.get(tail))
        try:
            # A trailing NBSP collapsed into the word's separating space; keep the space.
            return bytes([ord(lead), byte]).decode('utf-8') + (' ' if tail == ' ' else '')
        except (TypeError, UnicodeDecodeError):
            return match.group(0)
    return ' '.join(unicodedata.normalize('NFC', _MOJIBAKE.sub(fix, name)).split())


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
        player = repair_mojibake(player)
        if (season, team, player) in exact:
            return player
        matches = candidates.get((season, team, identity_key(player)), set())
        return next(iter(matches)) if len(matches) == 1 else player
    return resolve
