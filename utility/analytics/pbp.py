"""Normalize an ESPN summary payload into typed play-by-play events.

ESPN's feed is undocumented, so every field is optional and anything that
cannot be read honestly is reported in ``flags`` instead of guessed.

Event kinds: ``shot``, ``ft``, ``rebound``, ``turnover``, ``steal``,
``block``, ``foul``, ``sub_in``, ``sub_out``, ``timeout``, ``jumpball``,
``period_end`` and ``other``. Every event carries ``period``, ``clock``
(seconds left in the period), ``elapsed`` (game seconds since tip) and the
canonical ``team`` (``None`` for neutral events).
"""
import math
import re

from utility.player_identity import identity_key

ZONES = ('rim', 'short_mid', 'long_two', 'corner_three', 'above_break_three')
ZONE_LABELS = {'rim': 'at the rim', 'short_mid': 'short midrange', 'long_two': 'long two',
               'corner_three': 'corner three', 'above_break_three': 'above-the-break three',
               'two_unknown': 'two (location unknown)', 'three_unknown': 'three (location unverified)'}
HOOP = (25.0, 4.0)  # ESPN half-court coordinates, feet; verified per game below.
COORD_TOLERANCE_FT = 3.0
COORD_MIN_SHOTS = 20
DISTANCE = re.compile(r'(\d+)-foot')
TRIP = re.compile(r'(\d+) of (\d+)')


def period_length(period):
    return 1200 if period <= 2 else 300


def period_start(period):
    return 1200 * (period - 1) if period <= 2 else 2400 + 300 * (period - 3)


def period_label(period):
    return f'H{period}' if period <= 2 else f'OT{period - 2}' if period > 3 else 'OT'


def clock_text(seconds):
    seconds = max(0, int(round(seconds)))
    return f'{seconds // 60}:{seconds % 60:02d}'


def when(period, clock):
    return f'{period_label(period)} {clock_text(clock)}'


def when_elapsed(elapsed, final_period=2):
    """Label a game-elapsed second as period plus clock remaining."""
    for period in range(1, max(final_period, 2) + 1):
        end = period_start(period) + period_length(period)
        if elapsed <= end or period == max(final_period, 2):
            return when(period, end - elapsed)
    return ''


def _int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _clock(display):
    text = str(display or '').strip()
    match = re.fullmatch(r'(\d{1,2}):(\d{2})(?:\.\d+)?', text)
    if match:
        return int(match[1]) * 60 + int(match[2])
    try:
        return float(text)
    except ValueError:
        return None


def _participants(play):
    found = []
    for item in play.get('participants') or []:
        athlete = (item or {}).get('athlete') if isinstance(item, dict) else None
        if isinstance(athlete, dict) and athlete.get('id'):
            found.append(str(athlete['id']))
    return found


SUFFIXES = {'jr', 'sr', 'ii', 'iii', 'iv', 'v'}


def _loose(name):
    return tuple(part for part in identity_key(name) if part not in SUFFIXES)


def match_name(espn_name, names):
    """The box-score spelling of an ESPN name, or ``None``: exact identity
    first, then ignoring suffixes (Jr., II), only when unambiguous."""
    for key in (identity_key, _loose):
        found = [name for name in names if key(name) == key(espn_name)]
        if len(found) == 1:
            return found[0]
    return None


def roster(payload, sides, box_names=None):
    """ESPN athletes keyed by id: canonical team, display and box-score names,
    starter flag and ESPN box minutes. ``box_names`` maps team -> names in the
    canonical box score so the store uses the same spelling."""
    players, starters = {}, {team: [] for team in sides.values()}
    groups = ((payload.get('boxscore') or {}).get('players')) or []
    for group in groups if isinstance(groups, list) else []:
        team = sides.get(str(((group or {}).get('team') or {}).get('id')))
        stats = ((group.get('statistics') or [{}])[0]) if team else {}
        keys = stats.get('keys') or []
        names = (box_names or {}).get(team, [])
        for athlete in stats.get('athletes') or []:
            person = athlete.get('athlete') or {}
            if not person.get('id'):
                continue
            espn_name = person.get('displayName') or person.get('shortName') or str(person['id'])
            name = match_name(espn_name, names) or espn_name
            values = athlete.get('stats') or []
            row = dict(zip(keys, values)) if len(values) == len(keys) else {}
            minutes = _int(row.get('minutes'))
            pid = str(person['id'])
            players[pid] = dict(id=pid, team=team, name=name, espn_name=espn_name, starter=athlete.get('starter') is True,
                                played=not athlete.get('didNotPlay') and (minutes or 0) > 0, minutes=minutes,
                                position=((person.get('position') or {}).get('abbreviation')))
            if athlete.get('starter') is True:
                starters[team].append(pid)
    return players, starters


def _kind(play_type, text, play):
    kind = play_type.lower()
    lower = text.lower()
    if kind == 'substitution':
        return 'sub_in' if 'subbing in' in lower else 'sub_out' if 'subbing out' in lower else 'other'
    if 'free throw' in kind or 'freethrow' in kind:
        return 'ft'
    if play.get('shootingPlay') is True and _int(play.get('pointsAttempted')) in (2, 3):
        return 'shot'
    if 'rebound' in kind:
        return 'rebound'
    if 'turnover' in kind:
        return 'turnover'
    if kind == 'steal':
        return 'steal'
    if 'block' in kind:
        return 'block'
    if 'foul' in kind:
        return 'foul'
    if 'timeout' in kind.replace(' ', ''):
        return 'timeout'
    if kind in ('end period', 'end game'):
        return 'period_end'
    if 'jumpball' in kind.replace(' ', ''):
        return 'jumpball'
    return 'other'


def _shot_type(text):
    lower = text.lower()
    for word, label in (('dunk', 'dunk'), ('tip', 'tip'), ('layup', 'layup'), ('hook', 'hook')):
        if word in lower:
            return label
    return 'jumper'


def _coordinate(play):
    coordinate = play.get('coordinate') or {}
    x, y = coordinate.get('x'), coordinate.get('y')
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)) or x < 0 or y < 0 or x > 50 or y > 94:
        return None
    return float(x), float(y)


def verify_coordinates(events):
    """Coordinates count only when they agree with what this game's shots say about themselves: the distance in
    ESPN's own "N-foot" text, or (scorers whose text gives no distance) the shot itself, threes from beyond the arc
    and layups, dunks and tips at the rim."""
    pairs = [(math.hypot(e['coord'][0] - HOOP[0], e['coord'][1] - HOOP[1]), e['distance'])
             for e in events if e['kind'] == 'shot' and e.get('coord') and e.get('distance') is not None]
    if len(pairs) < COORD_MIN_SHOTS:
        return _verify_by_shot(events, len(pairs))
    error = sum(abs(a - b) for a, b in pairs) / len(pairs)
    return dict(verified=error <= COORD_TOLERANCE_FT, shots=len(pairs), mean_error_ft=round(error, 2))


THREE_MIN_FT, RIM_MAX_FT, SHOT_AGREEMENT = 19.5, 6.0, 0.9


def _verify_by_shot(events, text_pairs):
    """Without text distances: at least 90% of located threes sit beyond 19.5 ft and of layups, dunks and tips
    inside 6 ft."""
    checks = []
    for e in events:
        if e['kind'] != 'shot' or not e.get('coord'):
            continue
        distance = math.hypot(e['coord'][0] - HOOP[0], e['coord'][1] - HOOP[1])
        if e['value'] == 3:
            checks.append(distance >= THREE_MIN_FT)
        elif e['shot_type'] in ('dunk', 'layup', 'tip'):
            checks.append(distance <= RIM_MAX_FT)
    agreement = sum(checks) / len(checks) if checks else 0
    return dict(verified=len(checks) >= COORD_MIN_SHOTS and agreement >= SHOT_AGREEMENT, shots=text_pairs,
                mean_error_ft=None, method='shot_types', agreement=round(agreement, 3), checked=len(checks))


def zone(event, coordinates_ok):
    distance, value, coord = event.get('distance'), event['value'], event.get('coord')
    if value == 3:
        if not coordinates_ok or not coord or math.hypot(coord[0] - HOOP[0], coord[1] - HOOP[1]) < THREE_MIN_FT:
            return 'three_unknown'
        return 'corner_three' if coord[1] <= 7 and abs(coord[0] - HOOP[0]) >= 19 else 'above_break_three'
    if distance is None and event['shot_type'] in ('dunk', 'layup', 'tip'):
        distance = 0
    if distance is None and coordinates_ok and coord:
        distance = math.hypot(coord[0] - HOOP[0], coord[1] - HOOP[1])
    if distance is None:
        return 'two_unknown'
    return 'rim' if distance <= 4 else 'short_mid' if distance <= 14 else 'long_two'


def parse(payload, sides, box_names=None):
    """Return ``dict(events, players, starters, final, final_period, flags,
    coordinates)``. ``sides`` maps ESPN team ids to canonical names."""
    flags = []
    players, starters = roster(payload, sides, box_names)
    homeaway = {}
    try:
        for competitor in payload['header']['competitions'][0]['competitors']:
            team = sides.get(str(competitor['team']['id']))
            if team:
                homeaway[team] = competitor.get('homeAway')
    except (KeyError, IndexError, TypeError):
        pass
    plays = payload.get('plays') if isinstance(payload.get('plays'), list) else []
    rows = []
    for index, play in enumerate(plays):
        if not isinstance(play, dict):
            continue
        period = _int((play.get('period') or {}).get('number'))
        clock = _clock((play.get('clock') or {}).get('displayValue'))
        if period is None or clock is None:
            continue
        rows.append((_int(play.get('sequenceNumber')) or index, index, period, clock, play))
    # ESPN sometimes logs a play late with a higher sequence number; the game
    # clock decides the order and the sequence breaks ties within one second.
    rows.sort(key=lambda row: (row[2], -min(row[3], period_length(row[2])), row[0], row[1]))
    events = []
    for order, (_, _, period, clock, play) in enumerate(rows):
        text = str(play.get('text') or '').replace('\n', ' ')
        people = _participants(play)
        for pid in people:  # Use the box-score spelling everywhere in the store.
            person = players.get(pid)
            if person and person['espn_name'] != person['name']:
                text = text.replace(person['espn_name'], person['name'])
        play_type = str((play.get('type') or {}).get('text') or '')
        team = sides.get(str((play.get('team') or {}).get('id') or ''))
        kind = _kind(play_type, text, play)
        clock = min(clock, period_length(period))
        event = dict(index=order, id=str(play.get('id') or order), period=period, clock=clock,
                     elapsed=period_start(period) + period_length(period) - clock, team=team, kind=kind,
                     type=play_type, text=text[:160], player=people[0] if people else None)
        scores = {}
        for name, side in homeaway.items():
            scores[name] = _int(play.get('awayScore' if side == 'away' else 'homeScore'))
        event['score'] = scores
        if kind == 'shot':
            value = _int(play.get('pointsAttempted'))
            distance = DISTANCE.search(text)
            event.update(value=value, made=play.get('scoringPlay') is True, shot_type=_shot_type(text),
                         distance=int(distance[1]) if distance else None, coord=_coordinate(play),
                         assist=people[1] if len(people) > 1 and 'assist' in text.lower() else None,
                         points=value if play.get('scoringPlay') is True else 0)
        elif kind == 'ft':
            trip = TRIP.search(text)
            made = play.get('scoringPlay') is True
            event.update(made=made, points=1 if made else 0, trip=(int(trip[1]), int(trip[2])) if trip else (1, 1),
                         technical='technical' in text.lower(), and_one=False, flagrant='flagrant' in text.lower())
        elif kind == 'rebound':
            lower = play_type.lower()
            event.update(dead_ball='dead ball' in lower or 'deadball' in text.lower(),
                         espn_offensive='offensive' in lower, offensive=None)
        elif kind == 'turnover':
            event.update(live=False, stolen_by=None)
        elif kind == 'foul':
            lower = (play_type + ' ' + text).lower()
            event.update(technical='technical' in lower, offensive='offensive' in lower or 'charge' in lower,
                         flagrant='flagrant' in lower, awards_fts=False)
        events.append(event)
    _link(events)
    coordinates = verify_coordinates(events)
    if not coordinates['verified']:
        flags.append('shot_coordinates_unverified')
    for event in events:
        if event['kind'] == 'shot':
            event['zone'] = zone(event, coordinates['verified'])
    final_period = max((e['period'] for e in events), default=2)
    final = {team: 0 for team in sides.values()}
    for event in events:
        if event['team'] in final and event['kind'] in ('shot', 'ft'):
            final[event['team']] += event['points']
    return dict(events=events, players=players, starters=starters, final=final, final_period=max(final_period, 2),
                flags=flags, coordinates=coordinates, homeaway=homeaway, sides=dict(sides))


def _same_clock(events, index):
    """Indices of events sharing ``events[index]``'s elapsed second."""
    elapsed = events[index]['elapsed']
    low = index
    while low > 0 and events[low - 1]['elapsed'] == elapsed:
        low -= 1
    high = index
    while high + 1 < len(events) and events[high + 1]['elapsed'] == elapsed:
        high += 1
    return range(low, high + 1)


def _link(events):
    """Cross-event facts: steals make live-ball turnovers, and-one and
    technical free throws, fouls that sent the opponent to the line."""
    for index, event in enumerate(events):
        kind = event['kind']
        if kind == 'steal':
            for back in range(index - 1, max(-1, index - 4), -1):
                prior = events[back]
                if prior['kind'] == 'turnover' and prior['elapsed'] == event['elapsed'] and prior['team'] != event['team']:
                    prior.update(live=True, stolen_by=event['player'])
                    event['turnover_index'] = back
                    break
        elif kind == 'block':
            for back in range(index - 1, max(-1, index - 4), -1):
                prior = events[back]
                if prior['kind'] == 'shot' and not prior['made'] and prior['team'] != event['team']:
                    prior['blocked_by'] = event['player']
                    break
        elif kind == 'ft' and event['trip'] == (1, 1) and not event['technical']:
            window = [events[i] for i in _same_clock(events, index)]
            if any(e['kind'] == 'shot' and e['made'] and e['team'] == event['team'] for e in window):
                event['and_one'] = True
            elif any(e['kind'] == 'foul' and e.get('technical') for e in window):
                event['technical'] = True
    for index, event in enumerate(events):
        if event['kind'] == 'foul' and not event['technical'] and not event['offensive']:
            for i in _same_clock(events, index):
                other = events[i]
                if i > index and other['kind'] == 'ft' and other['team'] and other['team'] != event['team'] \
                        and not other['technical']:
                    event['awards_fts'] = True
                    event['ft_trip'] = other['trip'][1]
                    break
