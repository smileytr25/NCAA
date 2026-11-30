"""Watch with Pivot: booklet-grade analytics at each point in a game, never using plays after that point.

The Analytics booklet's engine (``utility.analytics``) is built for finished games: it checks play-by-play points
against the final score and leans on the final box score. Here only its spoiler-safe parts are reused, on the
play-by-play alone: ``pbp.parse`` (shot zones and types, linked steals and and-ones), ``possessions.split``
(possessions, second chances, transition) and ``lineups.track`` (who was on the floor). Snapshots are cut at
checkpoints (timeouts, period ends and every four minutes of game clock), and each one counts only events up to
its checkpoint, so the companion panel can show the latest snapshot at or before your point in the game.

Season context comes from ``inputs.load_inputs`` (box scores and KenPom), keeping only games strictly before this
one, so a finished game's own line never leaks into "season average".
"""
import copy
import logging
import math
import time

from utility.analytics.lineups import finish, on_off, rollup, track
from utility.analytics.pbp import match_name, parse
from utility.analytics.possessions import split

SEGMENT = 240  # A checkpoint every four minutes of game clock, besides timeouts and period ends.
# 'three' is every three; the corner and above-the-break rows split the ones ESPN located (a subset).
ZONES = ('rim', 'short_mid', 'long_two', 'three', 'corner_three', 'above_break_three')
ZONE_LABELS = {'rim': 'At the rim', 'short_mid': 'Short midrange', 'long_two': 'Long two', 'three': 'Three'}
UNIT_MIN_SECONDS = 90
MIN_SEASON_GAMES = 2
_SEASON_CACHE = {}
SEASON_TTL = 1800


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def _round(value, digits=3):
    return None if value is None or not math.isfinite(value) else round(value, digits)


def _zone(event):
    zone = event.get('zone') or ''
    if zone.endswith('three') or event.get('value') == 3:
        return 'three'
    if zone in ('rim', 'short_mid', 'long_two'):
        return zone
    return 'rim' if event.get('shot_type') in ('dunk', 'layup', 'tip') else 'short_mid'


# ------------------------------------------------------------------ season context (pregame, spoiler-free)

def _team_season(rows, gameid, day):
    rows = [row for row in rows if str(row.get('date') or '') < day and row.get('gameid') != gameid]
    if len(rows) < MIN_SEASON_GAMES:
        return dict(games=len(rows))
    total = {}
    for row in rows:
        for key, value in row.items():
            if isinstance(value, (int, float)) and (key.startswith('team_') or key.startswith('opponent_')):
                total[key] = total.get(key, 0) + value

    def factors(side, other):
        fga, fgm, fg3m, fg3a = (total.get(f'{side}_{k}', 0) for k in ('fga', 'fgm', 'fg3m', 'fg3a'))
        fta, ftm, orb, tov, pts = (total.get(f'{side}_{k}', 0) for k in ('fta', 'ftm', 'orb', 'tov', 'pts'))
        poss = total.get(f'{side}_poss') or (fga - orb + tov + 0.475 * fta)
        return dict(efg=_ratio(fgm + 0.5 * fg3m, fga), tov=_ratio(tov, poss), orb=_ratio(orb, orb + total.get(f'{other}_drb', 0)),
                    ftr=_ratio(fta, fga), ppp=_ratio(pts, poss), three_rate=_ratio(fg3a, fga), three_pct=_ratio(fg3m, fg3a),
                    ft_pct=_ratio(ftm, fta), pace=_ratio(poss, len(rows)), ast_rate=_ratio(total.get(f'{side}_ast', 0), fgm))
    offense, defense = factors('team', 'opponent'), factors('opponent', 'team')
    return dict(games=len(rows), offense={k: _round(v) for k, v in offense.items()},
                defense={k: _round(v) for k, v in defense.items()})


def _player_season(rows, gameid, day):
    by_player = {}
    for row in rows:
        if str(row.get('date') or '') < day and row.get('gameid') != gameid and (row.get('mp') or 0) > 0:
            by_player.setdefault(row['player'], []).append(row)
    out = {}
    for name, games in by_player.items():
        n = len(games)
        total = lambda key: sum((g.get(key) or 0) for g in games)
        fga, fta = total('fga'), total('fta')
        out[name] = dict(games=n, mpg=round(total('mp') / n, 1), ppg=round(total('pts') / n, 1), rpg=round(total('trb') / n, 1),
                         apg=round(total('ast') / n, 1), tpm=round(total('fg3m') / n, 1), high=max((g.get('pts') or 0) for g in games),
                         reb_high=max((g.get('trb') or 0) for g in games),
                         ts=_round(_ratio(total('pts'), 2 * (fga + 0.44 * fta))), fg_pct=_round(_ratio(total('fgm'), fga)),
                         three_pct=_round(_ratio(total('fg3m'), total('fg3a'))), ft_pct=_round(_ratio(total('ftm'), fta)),
                         threes_made=int(total('fg3m')), threes_tried=int(total('fg3a')), **_three_streak(games))
    return out


def _three_streak(games):
    """Threes missed in a row coming into tonight, counted back through whole games with no make.

    Box scores don't order shots within a game, so the count stops at the last game with a make: it is a floor
    ("missed at least his last N"), never an overstatement.
    """
    missed, cold_games, since = 0, 0, None
    for game in sorted(games, key=lambda g: str(g.get('date') or ''), reverse=True):
        made, tried = int(game.get('fg3m') or 0), int(game.get('fg3a') or 0)
        if made:
            since = str(game.get('date') or '')[:10] or None
            break
        if tried:
            missed += tried
            cold_games += 1
    return dict(three_cold=missed, three_cold_games=cold_games, three_last_make=since)


def season_context(connection, game, espn_sides, roster):
    """Pregame context for both teams and their players; ``roster`` maps ESPN id -> {name, side}. Cached per game."""
    sides_listed = {person.get('side') for person in roster.values()}
    key = (str(game['gameid']), frozenset(sides_listed))  # before tipoff ESPN may not list a roster yet
    hit = _SEASON_CACHE.get(key)
    if hit and time.monotonic() - hit[0] < SEASON_TTL:
        return hit[1]
    from utility.analytics.inputs import load_inputs
    from utility.game_assessment_context import _resolver
    from utility.util import get_season
    day = str(game['date'])[:10]
    season = get_season(day)
    resolve = _resolver(connection, season)
    inputs = load_inputs(connection, dict(game, date=day, season=season), resolve, espn_sides)
    teams, players, roster = {}, {}, dict(roster)
    for side, name in (('away', game['away_team']), ('home', game['home_team'])):
        teams[side] = dict(_team_season(inputs['team_games'].get(name) or [], key[0], day), kenpom=inputs['kenpom'].get(name))
        season_players = _player_season(inputs['player_games'].get(name) or [], key[0], day)
        names = list(season_players)
        if side not in sides_listed:  # No ESPN roster yet (pregame): the team's own season roster stands in.
            roster.update({f'season:{side}:{found}': dict(name=found, side=side) for found in names})
        for pid, person in roster.items():
            if person.get('side') != side:
                continue
            found = match_name(person['name'], names)
            if found:
                players[pid] = season_players[found]
    context = dict(teams=teams, players=players, roster_side={pid: person.get('side') for pid, person in roster.items()},
                   names={pid: person.get('name') for pid, person in roster.items()})
    try:  # Who the players are, last season, and ranks (utility.pivot_background); the notes work without it.
        from utility.pivot_background import background
        context['background'] = background(connection, dict(game, date=day), roster, resolve)
    except Exception:  # noqa: BLE001 - background is extra
        logging.getLogger(__name__).exception('Pivot background failed for %s', key[0])
    _SEASON_CACHE[key] = (time.monotonic(), context)
    return context


# ------------------------------------------------------------------ in-game snapshots

def _checkpoints(events):
    """Indexes (in parse order) after which a snapshot is taken."""
    marks, boundary = [], SEGMENT
    for index, event in enumerate(events):
        if event['kind'] in ('timeout', 'period_end'):
            marks.append(index)
        elif event['elapsed'] >= boundary:
            marks.append(max(0, index - 1))
        while event['elapsed'] >= boundary:
            boundary += SEGMENT
    if events:
        marks.append(len(events) - 1)
    return sorted(set(marks))


def _team_line(events, possessions, upto, team, opponent):
    line = dict(pts=0, fgm=0, fga=0, tpm=0, tpa=0, ftm=0, fta=0, orb=0, drb=0, tov=0, ast=0, stl=0, blk=0, pf=0,
                transition=0, second_chance=0, off_turnover=0, assisted=0)
    zones = {zone: dict(made=0, att=0) for zone in ZONES}
    types = {}
    for event in events[:upto + 1]:
        kind, mine = event['kind'], event['team'] == team
        if kind == 'shot' and mine:
            zone = _zone(event)
            zones[zone]['att'] += 1
            spot = event.get('zone') if event.get('zone') in ('corner_three', 'above_break_three') else None
            if spot:
                zones[spot]['att'] += 1
                zones[spot]['made'] += 1 if event['made'] else 0
            line['fga'] += 1
            line['tpa'] += event['value'] == 3
            types.setdefault(event.get('shot_type') or 'jumper', dict(made=0, att=0))['att'] += 1
            if event['made']:
                zones[zone]['made'] += 1
                line['fgm'] += 1
                line['tpm'] += event['value'] == 3
                line['assisted'] += 1 if event.get('assist') else 0
                types[event.get('shot_type') or 'jumper']['made'] += 1
        elif kind == 'ft' and mine:
            line['fta'] += 1
            line['ftm'] += 1 if event['made'] else 0
        elif kind == 'rebound' and mine and event.get('offensive') is not None:
            line['orb' if event['offensive'] else 'drb'] += 1
        elif kind == 'turnover' and mine:
            line['tov'] += 1
        elif kind == 'steal' and mine:
            line['stl'] += 1
        elif kind == 'block' and mine:
            line['blk'] += 1
        elif kind == 'foul' and mine:
            line['pf'] += 1
        if kind in ('shot', 'ft') and mine:
            line['pts'] += event['points']
    ended = [p for p in possessions if p.get('end_index', math.inf) <= upto]
    own = [p for p in ended if p['offense'] == team]
    line['poss'] = len(own)
    line['transition'] = sum(p.get('transition_points') or 0 for p in own)
    line['second_chance'] = sum(p.get('second_chance_points') or 0 for p in own)
    line['off_turnover'] = sum(p['points'] for p in own if p.get('start_kind') in ('live_turnover', 'dead_turnover'))
    return line, zones, types


def _factors(line, opponent_line):
    poss = line['poss'] or (line['fga'] - line['orb'] + line['tov'] + 0.475 * line['fta'])
    return dict(efg=_round(_ratio(line['fgm'] + 0.5 * line['tpm'], line['fga'])), tov=_round(_ratio(line['tov'], poss)),
                orb=_round(_ratio(line['orb'], line['orb'] + opponent_line['drb'])), ftr=_round(_ratio(line['fta'], line['fga'])),
                ppp=_round(_ratio(line['pts'], poss)), three_rate=_round(_ratio(line['tpa'], line['fga'])),
                three_pct=_round(_ratio(line['tpm'], line['tpa'])), ft_pct=_round(_ratio(line['ftm'], line['fta'])))


def _truncate_stints(stints, events, possessions, upto, until):
    """The stints as of ``events[upto]`` (game second ``until``): time, points and possessions so far only."""
    points = [dict((team, 0) for team in stint['points']) for stint in stints]
    possession_counts = [dict((team, 0) for team in stint['possessions']) for stint in stints]
    for event in events[:upto + 1]:
        stint = event.get('stint')
        if stint is not None and event['kind'] in ('shot', 'ft') and event['team'] in points[stint]:
            points[stint][event['team']] += event['points']
    for possession in possessions:
        first = possession['events'][0] if possession['events'] else None
        if first is not None and first <= upto and possession.get('stint') is not None:
            possession_counts[possession['stint']][possession['offense']] += 1
    out = []
    for index, stint in enumerate(stints):
        if stint['start'] > until or (stint['start'] == until and not any(points[index].values())):
            continue
        end = min(stint['end'] if stint['end'] is not None else until, until)
        out.append(dict(stint, end=end, seconds=max(0, end - stint['start']), points=points[index],
                        possessions=possession_counts[index]))
    return out


def _lineups(stints, team, opponent, roster):
    if not stints:
        return None
    players, total = on_off(stints, team, opponent)
    onoff = []
    for pid, row in players.items():
        on, off = row['on'], row['off']
        if on['seconds'] < 30:
            continue
        onoff.append(dict(id=pid, name=(roster.get(pid) or {}).get('name') or pid, minutes=on['minutes'], plus_minus=on['plus_minus'],
                          on_net=on['net_per_100'], off_net=off['net_per_100'], off_minutes=off['minutes']))
    onoff.sort(key=lambda row: (-row['minutes'], row['name']))
    units = [dict(ids=list(group), names=[(roster.get(pid) or {}).get('short') or (roster.get(pid) or {}).get('name') or pid for pid in group],
                  minutes=row['minutes'], plus_minus=row['plus_minus'], net=row['net_per_100'], points_for=row['points_for'],
                  points_against=row['points_against'])
             for group, row in rollup(stints, team, opponent, 5).items() if row['seconds'] >= UNIT_MIN_SECONDS]
    units.sort(key=lambda row: (-row['plus_minus'], -row['minutes']))
    return dict(onoff=onoff, units=units[:4] + ([units[-1]] if len(units) > 4 else []), minutes={p['id']: p['minutes'] for p in onoff})


def _droughts(events, upto, team):
    """Longest stretch (game seconds) without a field goal, and the current one."""
    last, longest = 0.0, 0.0
    for event in events[:upto + 1]:
        if event['kind'] == 'shot' and event['team'] == team and event['made']:
            longest = max(longest, event['elapsed'] - last)
            last = event['elapsed']
    now = events[upto]['elapsed'] if upto >= 0 else 0
    return dict(longest=round(max(longest, now - last)), current=round(now - last))


def snapshots(payload, sides, away, home, roster):
    """``[{id, t, teams: {away, home}, lineups, players}]`` at each checkpoint, oldest first.

    ``sides`` maps ESPN team id -> our team name; ``roster`` maps ESPN athlete id -> {name, short, side}.
    """
    parsed = parse(copy.deepcopy(payload), sides)
    events = parsed['events']
    if not events:
        return []
    possessions = split(events, (away, home))['possessions']
    try:
        tracked = track(parsed, possessions)
        stints, unreliable = tracked['stints'], set(tracked['unreliable'])
    except (KeyError, IndexError, TypeError, ValueError):
        stints, unreliable = [], {away, home}
    side_of = {away: 'away', home: 'home'}
    out = []
    for upto in _checkpoints(events):
        until = events[upto]['elapsed']
        teams = {}
        lines = {}
        for team, opponent in ((away, home), (home, away)):
            lines[team] = _team_line(events, possessions, upto, team, opponent)
        cut = _truncate_stints(stints, events, possessions, upto, until) if stints else []
        for team, opponent in ((away, home), (home, away)):
            line, zones, types = lines[team]
            teams[side_of[team]] = dict(
                line=line, factors=_factors(line, lines[opponent][0]),
                zones={zone: dict(value, pct=_round(_ratio(value['made'], value['att'])),
                                  share=_round(_ratio(value['att'], line['fga']))) for zone, value in zones.items()},
                types=types, droughts=_droughts(events, upto, team),
                lineups=None if team in unreliable else _lineups(cut, team, opponent, roster))
        out.append(dict(id=events[upto]['id'], t=until, period=events[upto]['period'], kind=events[upto]['kind'], teams=teams))
    return out


def _pct(value):
    return f'{round(100 * value)}%'


# ------------------------------------------------------------------ keys to the game (pregame)

# Typical Division I rates, for judging whether a season number is a strength or a weakness.
TYPICAL = dict(efg=0.505, tov=0.175, orb=0.29, ftr=0.32, three_rate=0.39, three_pct=0.34)
KEY_SCALE = dict(efg=0.03, tov=0.025, orb=0.04, ftr=0.06, three_rate=0.06, three_pct=0.025)


def _edge(offense, defense, key, high_good=True):
    """How much ``key`` favors the offense: its own rate and what the defense allows, both against typical."""
    mine, allowed = offense.get(key), defense.get(key)
    if mine is None or allowed is None:
        return None
    sign = 1 if high_good else -1
    return sign * ((mine - TYPICAL[key]) + (allowed - TYPICAL[key])) / KEY_SCALE[key]


def keys_to_game(season, names):
    """``{away: [text, ...], home: [...]}``: up to three keys per team from season numbers before this game."""
    teams = (season or {}).get('teams') or {}
    players = (season or {}).get('players') or {}
    roster_side = (season or {}).get('roster_side') or {}
    out = {}
    for side, other in (('away', 'home'), ('home', 'away')):
        mine, theirs = teams.get(side) or {}, teams.get(other) or {}
        offense, defense = mine.get('offense') or {}, theirs.get('defense') or {}
        my_defense, their_offense = mine.get('defense') or {}, theirs.get('offense') or {}
        name, opponent = names[side], names[other]
        keys = []
        if mine.get('games', 0) >= 2 and theirs.get('games', 0) >= 2:
            edge = _edge(offense, defense, 'efg')
            if edge is not None and abs(edge) >= 1.5:
                keys.append((abs(edge), f"{'Keep shooting it well' if edge > 0 else 'Find better shots'}: {name} posts a "
                                        f"{_pct(offense['efg'])} effective FG%; {opponent} allows {_pct(defense['efg'])}."))
            # Ball security: my turnover rate against what their defense forces.
            edge = _edge(offense, defense, 'tov', high_good=False)
            if edge is not None and abs(edge) >= 1.5:
                keys.append((abs(edge), f"{'Win the turnover battle' if edge > 0 else 'Protect the ball'}: {opponent} forces "
                                        f"turnovers on {_pct(defense['tov'])} of possessions; {name} gives it away on "
                                        f"{_pct(offense['tov'])}."))
            edge = _edge(offense, defense, 'orb')
            if edge is not None and edge >= 1.5:
                keys.append((edge, f"Crash the glass: {name} rebounds {_pct(offense['orb'])} of its misses; {opponent} "
                                   f"allows {_pct(defense['orb'])}."))
            elif edge is not None and edge <= -1.5:
                keys.append((-edge, f"Limit one-shot trips: {opponent} keeps teams to {_pct(defense['orb'])} offensive "
                                    f"rebounding; {name} gets {_pct(offense['orb'])}."))
            edge = _edge(offense, defense, 'ftr')
            if edge is not None and edge >= 1.5:
                keys.append((edge, f"Get to the line: {name} draws {offense['ftr']:.2f} free throws per shot; {opponent} "
                                   f"allows {defense['ftr']:.2f}."))
            # Their best weapon against my defense.
            edge = _edge(their_offense, my_defense, 'three_rate')
            if edge is not None and edge >= 1.5 and their_offense.get('three_pct') is not None:
                keys.append((edge, f"Run {opponent} off the line: {_pct(their_offense['three_rate'])} of its shots are threes "
                                   f"({_pct(their_offense['three_pct'])} made); {name} allows {_pct(my_defense['three_rate'])}."))
        # Tempo from KenPom.
        mine_k, theirs_k = mine.get('kenpom') or {}, theirs.get('kenpom') or {}
        if mine_k.get('tempo') and theirs_k.get('tempo') and abs(mine_k['tempo'] - theirs_k['tempo']) >= 3:
            faster = mine_k['tempo'] > theirs_k['tempo']
            keys.append((abs(mine_k['tempo'] - theirs_k['tempo']) / 2,
                         f"{'Push the pace' if faster else 'Slow it down'}: {name} plays at {mine_k['tempo']:.0f} possessions per "
                         f"40 minutes, {opponent} at {theirs_k['tempo']:.0f}."))
        # The player to feed.
        best = max(((row['ppg'], pid) for pid, row in players.items() if roster_side.get(pid) == side and row.get('games', 0) >= 2),
                   default=None)
        keys.sort(key=lambda row: -row[0])
        texts = [text for _, text in keys[:2 if best else 3]]
        if best and best[0] >= 10:
            row = players[best[1]]
            who = (season.get('names') or {}).get(best[1]) or 'Its top scorer'
            texts.append(f"Feed {who}: {row['ppg']} points a game this season ({_pct(row['ts']) + ' true shooting' if row.get('ts') else 'season best ' + str(row['high'])}).")
        out[side] = texts
    return out
