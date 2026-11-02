"""Shared exact/alias matching for imported US game broadcast listings."""
import re
import unicodedata
import math
from urllib.parse import urlparse


def name_key(name):
    value = unicodedata.normalize('NFKD', name or '').encode('ascii', 'ignore').decode().lower()
    value = re.sub(r'\bst\.$', 'state', value.strip())
    return re.sub(r'[^a-z0-9]', '', value)


def alias_index(mappings):
    # Only expand recorded aliases; never guess from a similar school name.
    index = {}
    for row in mappings:
        left, right = name_key(row['source_name']), name_key(row['canonical_name'])
        if left and right:
            index.setdefault(left, {left}).add(right)
            index.setdefault(right, {right}).add(left)
    return index


def names_match(left, right, aliases):
    a, b = name_key(left), name_key(right)
    return bool(a and b and (a == b or b in aliases.get(a, set()) or a in aliases.get(b, set())))


def pair_matches(away, home, other_away, other_home, aliases):
    return ((names_match(away, other_away, aliases) and names_match(home, other_home, aliases)) or
            (names_match(away, other_home, aliases) and names_match(home, other_away, aliases)))


def safe_espn_url(value):
    parsed = urlparse(value or '')
    return value if parsed.scheme == 'https' and (parsed.hostname or '').lower() in {'www.espn.com', 'espn.com'} else None


def projected_live_score(score, period, display_clock):
    """Project a live score to a 40-minute final using elapsed game time."""
    if score is None or period is None or not display_clock:
        return score
    try:
        minutes, seconds = (int(part) for part in str(display_clock).split(':', 1))
        remaining = minutes + seconds / 60
        period = int(period)
    except (TypeError, ValueError):
        return score
    if period == 1:
        elapsed = 20 - remaining
    elif period == 2:
        elapsed = 40 - remaining
    elif period > 2:
        elapsed = 40 + max(0, period - 2) * 5 - remaining
    else:
        return score
    fraction = min(1.0, max(0.25, elapsed / 40))
    return int(round(float(score) / fraction))


def attach_broadcasts(games, listings, mappings, score_cutoff=None):
    aliases = alias_index(mappings)
    for game in games:
        matches = [row for row in listings
                   if str(row['game_date'])[:10] == str(game['date'])[:10]
                   and pair_matches(game['away_team'], game['home_team'], row['away_team'], row['home_team'], aliases)]
        # Multiple source events for the same pair/date are ambiguous (e.g. a
        # doubleheader). Do not attach a potentially incorrect watch listing.
        listing = matches[0] if len(matches) == 1 else None
        if listing:
            game["espn_scheduled_at"] = listing.get("scheduled_at")
            game["broadcast_source_event_id"] = listing.get("source_event_id")
            game["broadcast_fetched_at"] = listing.get("fetched_at")
            game["espn_status_state"] = listing.get("status_state")
            game["espn_status_name"] = listing.get("status_name")
            game["espn_status_period"] = listing.get("status_period")
            game["espn_status_display_clock"] = listing.get("status_display_clock")
            if listing.get('status_state') == 'in' and listing.get('away_points') is not None:
                same = names_match(game['away_team'], listing['away_team'], aliases)
                live_away = listing['away_points'] if same else listing['home_points']
                live_home = listing['home_points'] if same else listing['away_points']
                game['projected_away_points'] = projected_live_score(live_away, listing.get('status_period'), listing.get('status_display_clock'))
                game['projected_home_points'] = projected_live_score(live_home, listing.get('status_period'), listing.get('status_display_clock'))
        canonical = game.get('home_points') is not None and game.get('away_points') is not None
        if canonical:
            game.setdefault('score_source', 'sports_reference')
            game.setdefault('box_score_available', True)
        if (not canonical and listing and listing.get('is_final') is not True
                and listing.get('away_points') is not None and listing.get('home_points') is not None
                and score_cutoff and str(game['date'])[:10] <= str(score_cutoff)[:10]):
            same = names_match(game['away_team'], listing['away_team'], aliases)
            game['away_points'] = listing['away_points'] if same else listing['home_points']
            game['home_points'] = listing['home_points'] if same else listing['away_points']
            game['score_source'] = 'espn'
            game['box_score_available'] = False
            game['score_status'] = 'in_progress'
            game['score_updated_at'] = listing.get('fetched_at')
        if (not canonical and listing and listing.get('is_final') is True
                and listing.get('away_points') is not None and listing.get('home_points') is not None
                and score_cutoff and str(game['date'])[:10] <= str(score_cutoff)[:10]):
            same = names_match(game['away_team'], listing['away_team'], aliases)
            game['away_points'] = listing['away_points'] if same else listing['home_points']
            game['home_points'] = listing['home_points'] if same else listing['away_points']
            game['score_source'] = 'espn'
            game['box_score_available'] = False
            game['score_status'] = 'final'
            game['score_updated_at'] = listing.get('fetched_at')
        game['watch'] = {'status': 'listed' if listing and listing['broadcasts'] else 'not_listed',
                         'broadcasts': listing['broadcasts'] if listing else [],
                         'source': listing['source'] if listing else None,
                         'source_url': safe_espn_url(listing.get('source_url')) if listing else None,
                         'updated_at': listing.get('fetched_at') if listing else None,
                         'region': 'US'}
    return games


def merge_final_cards(canonical, candidates, mappings):
    """Canonical rows take precedence over matching ESPN schedule cards."""
    aliases = alias_index(mappings)
    result = list(canonical)
    for game in candidates:
        if game.get('away_points') is None or game.get('home_points') is None:
            continue
        if game.get('score_source') == 'espn' and game.get('score_status') != 'final':
            continue
        if not any(str(row['date'])[:10] == str(game['date'])[:10] and
                   pair_matches(row['away_team'], row['home_team'], game['away_team'], game['home_team'], aliases)
                   for row in result):
            result.append(game)
    return sorted(result, key=lambda row: (str(row['date']), row['gameid']), reverse=True)
