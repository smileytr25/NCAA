"""Team season profiles: a team's March profile, built from every saved game page.

The booklet opens each team's chapter with this page. It answers the questions
a bracket needs answered, in order: who is this team (identity tags and a
one-line read), how good is each part of it against the rest of Division I
(percentiles), does it pass the usual March tests (the checklist), what
separates its best games from its worst (the winning formula), what has it
proven (the résumé) and who carries it (rotation, closers, best lineups).

``season_lines`` reads every saved page for a season once and turns it into
one line per team per game. It is cached per season until a page changes, so
building 365 chapter profiles costs one pass over the archive.
"""
from collections import defaultdict
import gzip
import json
import math
import statistics
import threading

from utility.analytics.archive import team_key

MIN_GAMES = 3  # A team needs this many saved games to be ranked against Division I.
ZONES = ('rim', 'short_mid', 'long_two', 'corner_three', 'above_break_three')
BOX = ('fgm', 'fga', 'fg3m', 'fg3a', 'ftm', 'fta', 'orb_count', 'drb', 'ast', 'tov_count', 'stl', 'blk')

# Study trapezoid (pace against adjusted margin); the same reference as the frontend's trapezoid.js.
TRAPEZOID = dict(floor=25, slow=62, fast=70, slope=6.4, near=2)

_cache = {}
_lock = threading.Lock()


# ------------------------------------------------------------------ helpers

def _num(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _r(value, digits=1):
    return None if value is None else round(value, digits)


def _mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def _sd(values):
    values = [v for v in values if v is not None]
    return statistics.pstdev(values) if len(values) >= 3 else None


def _ratio(top, bottom, scale=100):
    return None if top is None or not bottom else scale * top / bottom


def _metric(store, group, team=None):
    for metric in store.get('metrics') or []:
        if metric.get('group') == group and (team is None or metric.get('team') == team):
            return metric.get('value')
    return None


def _metrics(store, group, team=None):
    return [m for m in store.get('metrics') or [] if m.get('group') == group and (team is None or m.get('team') == team)]


def _record(lines):
    wins = sum(1 for line in lines if line['won'])
    return [wins, len(lines) - wins]


def ordinal(number):
    number = int(number)
    suffix = 'th' if 10 <= number % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(number % 10, 'th')
    return f'{number}{suffix}'


def _signed(value, digits=1):
    if value is None:
        return '—'
    text = f'{value:+.{digits}f}'
    return text.replace('+0.0', '0.0').replace('-0.0', '0.0')


# ------------------------------------------------------------------ one game, one team

def game_line(store, team, opponent, *, venue, date, gameid):
    """Everything the season profile needs from one game, from ``team``'s side. None when the box is missing."""
    tables = store.get('tables') or {}
    boxes = tables.get('teams') or {}
    mine, theirs = boxes.get(team) or {}, boxes.get(opponent) or {}
    points, allowed = _num(mine.get('points')), _num(theirs.get('points'))
    if points is None or allowed is None:
        return None
    poss = _num(mine.get('possessions')) or _num(theirs.get('possessions'))
    opp_poss = _num(theirs.get('possessions')) or poss
    line = dict(gameid=gameid, date=date, opponent=opponent, venue=venue, points=points, allowed=allowed,
                margin=points - allowed, won=points > allowed, poss=poss, opp_poss=opp_poss,
                us={key: _num(mine.get(key)) for key in BOX}, them={key: _num(theirs.get(key)) for key in BOX})
    line['net'] = (_ratio(points, poss) - _ratio(allowed, opp_poss)) if poss and opp_poss else None
    result = _metric(store, 'shape.result') or {}
    line['overtime'] = bool(result.get('overtimes'))
    leads = _metric(store, 'shape.leads') or {}
    line['largest_lead'] = _num((leads.get('largest') or {}).get(team))
    line['largest_deficit'] = _num((leads.get('largest') or {}).get(opponent))
    halves = (_metric(store, 'shape.halves') or {}).get('halftime') or {}
    line['half_margin'] = (_num(halves.get(team)) - _num(halves.get(opponent))) if halves.get(team) is not None and halves.get(opponent) is not None else None
    late = (_metric(store, 'late.entering') or {}).get('final_5') or {}
    entering, scored = late.get('entering') or {}, late.get('scored') or {}
    line['late_entering'] = (_num(entering.get(team)) - _num(entering.get(opponent))) if entering.get(team) is not None and entering.get(opponent) is not None else None
    line['late_scored'] = (_num(scored.get(team)) - _num(scored.get(opponent))) if scored.get(team) is not None and scored.get(opponent) is not None else None
    late_ft = _metric(store, 'late.ft_vs_season', team) or {}
    line['late_ftm'], line['late_fta'] = _num(late_ft.get('made')), _num(late_ft.get('attempts'))
    line['wp5'] = _num((_metric(store, 'late.wp_at_5') or {}).get(team))

    def zones(side):
        mix = _metric(store, 'shots.zone_mix', side) or {}
        made = {m['value'].get('zone'): m['value'] for m in _metrics(store, 'shots.zone_pct', side) if isinstance(m.get('value'), dict)}
        return {zone: dict(attempts=_num((mix.get(zone) or {}).get('attempts')), made=_num((made.get(zone) or {}).get('made')) or 0)
                for zone in ZONES if mix.get(zone)}
    line['zones'], line['opp_zones'] = zones(team), zones(opponent)

    def value(group, side, key):
        return _num((_metric(store, group, side) or {}).get(key))
    line['transition'] = (value('shots.transition', team, 'points'), value('shots.transition', opponent, 'points'))
    line['second_chance'] = (value('shots.putbacks', team, 'second_chance_points'), value('shots.putbacks', opponent, 'second_chance_points'))
    line['paint'] = (value('shots.three_rate', team, 'paint_points'), value('shots.three_rate', opponent, 'paint_points'))
    line['off_turnovers'] = (value('poss.turnovers', opponent, 'points_off'), value('poss.turnovers', team, 'points_off'))
    line['bench'] = value('balance.bench', team, 'points')
    line['top_share'] = value('balance.shares', team, 'top_share')
    resume = _metric(store, 'resume.opponent', team) or {}
    line['opp_rank_then'] = _num(resume.get('opponent_rank'))
    espn = _metric(store, 'forecast.espn') or {}
    spread, favorite = _num(espn.get('spread')), espn.get('favorite')
    line['expected'] = None if spread is None or favorite not in (team, opponent) else (spread if favorite == team else -spread)
    events = (tables.get('timeline') or {}).get('events') or []
    runs = [e for e in events if e.get('kind') == 'run']
    line['best_run'] = max((_num(e.get('points')) or 0 for e in runs if e.get('team') == team), default=0)
    line['worst_run'] = max((_num(e.get('points')) or 0 for e in runs if e.get('team') == opponent), default=0)

    late_players = _metric(store, 'late.players', team) or {}
    lineups = (tables.get('lineups') or {}).get(team) or {}
    onoff = {row.get('player'): row for row in lineups.get('onoff') or []}
    line['players'] = []
    for row in (tables.get('players') or {}).get(team) or []:
        name = row.get('player')
        on, off = (onoff.get(name) or {}).get('on') or {}, (onoff.get(name) or {}).get('off') or {}
        line['players'].append(dict(
            player=name, starter=bool(row.get('starter')), minutes=_num(row.get('minutes')), points=_num(row.get('points')),
            rebounds=_num(row.get('rebounds')), assists=_num(row.get('assists')),
            game_score=_num(row.get('game_score')), ts=_num(row.get('ts')), usage=_num(row.get('usage')),
            late_points=_num((late_players.get(name) or {}).get('points')),
            on_pm=_num(on.get('plus_minus')), on_min=_num(on.get('minutes')),
            off_pm=_num(off.get('plus_minus')), off_min=_num(off.get('minutes'))))
    line['units'] = [dict(players=sorted(u.get('players') or []), minutes=_num(u.get('minutes')) or 0,
                          plus_minus=_num(u.get('plus_minus')) or 0, possessions=_num(u.get('possessions')) or 0,
                          points_for=_num(u.get('points_for')) or 0, points_against=_num(u.get('points_against')) or 0)
                     for u in lineups.get('units') or [] if len(u.get('players') or []) == 5]
    closing = _metric(store, 'lineups.closing', team) or {}
    line['closing'] = sorted(closing.get('players') or [])
    return line


# ------------------------------------------------------------------ every team, every game

def season_lines(connection, season, resolve=None):
    """``{team: [game lines in date order]}`` for every team in the season's saved pages. Cached per season."""
    resolve = resolve or (lambda name: name)
    stamp = connection.execute('SELECT COUNT(*), MAX(built_at) FROM analytics_pages WHERE season=?', (season,)).fetchone()
    key = (season, tuple(stamp), id(resolve) if resolve else None)
    with _lock:
        cached = _cache.get(season)
        if cached and cached[0][:2] == key[:2]:
            return cached[1]
    rows = connection.execute('''SELECT gameid, game_date, away_team, home_team, neutral_site, store_gz
        FROM analytics_pages WHERE season=? ORDER BY game_date, gameid''', (season,)).fetchall()
    seen, lines = set(), defaultdict(list)
    for row in rows:
        away, home = resolve(row['away_team']), resolve(row['home_team'])
        matchup = (row['game_date'], frozenset((away, home)))
        if matchup in seen:
            continue  # One page per game, as in the booklet index.
        seen.add(matchup)
        store = json.loads(gzip.decompress(row['store_gz']))
        for team, opponent, stored, stored_opponent, side in (
                (away, home, row['away_team'], row['home_team'], 'away'), (home, away, row['home_team'], row['away_team'], 'home')):
            line = game_line(store, stored, stored_opponent, venue='neutral' if row['neutral_site'] else side,
                             date=row['game_date'], gameid=row['gameid'])
            if line:
                line['opponent'] = opponent
                lines[team].append(line)
    lines = dict(lines)
    with _lock:
        _cache[season] = (key, lines, {})
    return lines


def _table_cache(season):
    with _lock:
        return _cache.get(season, (None, None, {}))[2]


# ------------------------------------------------------------------ season measures

# key: (label, direction). Direction 1: higher is better; -1: lower is better; 0: style (neither).
MEASURES = {
    'ortg': ('Offensive efficiency', 1), 'efg': ('eFG%', 1), 'tov': ('Turnover rate', -1), 'orb': ('Offensive rebound rate', 1),
    'ftr': ('Free-throw rate', 1), 'three_pct': ('3P%', 1), 'two_pct': ('2P%', 1), 'ft_pct': ('FT%', 1), 'ast_rate': ('Assist rate', 1),
    'drtg': ('Defensive efficiency', -1), 'opp_efg': ('Opponent eFG%', -1), 'forced_tov': ('Forced turnover rate', 1),
    'dreb': ('Defensive rebound rate', 1), 'opp_ftr': ('Opponent free-throw rate', -1), 'opp_three_pct': ('Opponent 3P%', -1),
    'net': ('Net efficiency', 1), 'pace': ('Pace', 0), 'three_rate': ('3PA rate', 0), 'rim_share': ('Rim attempt share', 0),
    'mid_share': ('Mid-range share', 0), 'transition': ('Transition points', 1), 'transition_diff': ('Transition margin', 1),
    'second_chance_diff': ('Second-chance margin', 1), 'off_turnovers_diff': ('Points-off-turnovers margin', 1),
    'paint_diff': ('Paint margin', 1), 'bench': ('Bench points', 1), 'top_share': ('Top scorer share', 0),
    'consistency': ('Game-to-game swing', -1), 'three_swing': ('3P% swing', 0), 'late_net': ('Final-5 margin', 1),
    'second_half': ('Second-half margin', 1), 'vs_line': ('Margin against the line', 1),
}


def _sum(lines, side, key):
    values = [line[side].get(key) for line in lines]
    return sum(v for v in values if v is not None) if any(v is not None for v in values) else None


def season_measures(lines):
    """Pool a team's game lines into season measures (rates from summed counts, margins per game)."""
    if not lines:
        return {}
    us = {key: _sum(lines, 'us', key) for key in BOX}
    them = {key: _sum(lines, 'them', key) for key in BOX}
    poss = sum(line['poss'] or 0 for line in lines)
    opp_poss = sum(line['opp_poss'] or 0 for line in lines)
    points, allowed = sum(line['points'] for line in lines), sum(line['allowed'] for line in lines)
    m = {}
    m['ortg'], m['drtg'] = _ratio(points, poss), _ratio(allowed, opp_poss)
    m['net'] = m['ortg'] - m['drtg'] if m['ortg'] is not None and m['drtg'] is not None else None
    m['pace'] = _mean([line['poss'] for line in lines])

    def efg(box):
        return _ratio((box['fgm'] or 0) + 0.5 * (box['fg3m'] or 0), box['fga']) if box['fgm'] is not None else None
    m['efg'], m['opp_efg'] = efg(us), efg(them)
    m['tov'], m['forced_tov'] = _ratio(us['tov_count'], poss), _ratio(them['tov_count'], opp_poss)
    m['orb'] = _ratio(us['orb_count'], (us['orb_count'] or 0) + (them['drb'] or 0)) if us['orb_count'] is not None else None
    m['dreb'] = _ratio(us['drb'], (us['drb'] or 0) + (them['orb_count'] or 0)) if us['drb'] is not None else None
    m['ftr'], m['opp_ftr'] = _ratio(us['fta'], us['fga']), _ratio(them['fta'], them['fga'])
    m['ft_pct'], m['three_pct'] = _ratio(us['ftm'], us['fta']), _ratio(us['fg3m'], us['fg3a'])
    m['opp_three_pct'], m['three_rate'] = _ratio(them['fg3m'], them['fg3a']), _ratio(us['fg3a'], us['fga'])
    m['two_pct'] = _ratio((us['fgm'] or 0) - (us['fg3m'] or 0), (us['fga'] or 0) - (us['fg3a'] or 0)) if us['fga'] else None
    m['ast_rate'] = _ratio(us['ast'], us['fgm'])
    zone_attempts = defaultdict(float)
    zone_made = defaultdict(float)
    for line in lines:
        for zone, row in line['zones'].items():
            zone_attempts[zone] += row['attempts'] or 0
            zone_made[zone] += row['made'] or 0
    shots = sum(zone_attempts.values())
    m['rim_share'] = _ratio(zone_attempts['rim'], shots)
    m['rim_pct'] = _ratio(zone_made['rim'], zone_attempts['rim'])
    m['mid_share'] = _ratio(zone_attempts['short_mid'] + zone_attempts['long_two'], shots)

    def diff(key):
        pairs = [line[key] for line in lines if line[key][0] is not None and line[key][1] is not None]
        return _mean([a - b for a, b in pairs])
    m['transition'] = _mean([line['transition'][0] for line in lines])
    for key in ('transition', 'second_chance', 'off_turnovers', 'paint'):
        m[f'{key}_diff'] = diff(key)
    m['bench'] = _mean([line['bench'] for line in lines])
    m['top_share'] = _mean([line['top_share'] for line in lines])
    m['consistency'] = _sd([line['net'] for line in lines])
    m['three_swing'] = _sd([_ratio(line['us']['fg3m'], line['us']['fg3a']) for line in lines if (line['us']['fg3a'] or 0) >= 10])
    clutch = [line for line in lines if line['late_entering'] is not None and abs(line['late_entering']) <= 8]
    m['late_net'] = _mean([line['late_scored'] for line in clutch]) if clutch else None
    m['late_games'] = len(clutch)
    late_ftm, late_fta = sum(line['late_ftm'] or 0 for line in lines), sum(line['late_fta'] or 0 for line in lines)
    m['late_ft_pct'], m['late_fta'] = _ratio(late_ftm, late_fta), late_fta
    m['second_half'] = _mean([line['margin'] - line['half_margin'] for line in lines if line['half_margin'] is not None])
    m['first_half'] = _mean([line['half_margin'] for line in lines])
    lined = [line for line in lines if line['expected'] is not None]
    m['vs_line'] = _mean([line['margin'] - line['expected'] for line in lined]) if lined else None
    m['vs_line_games'] = len(lined)
    m['margin'] = _mean([line['margin'] for line in lines])
    return {key: value for key, value in m.items()}


def season_table(connection, season, resolve=None, division_one=None):
    """Season measures for every team with enough games: the population percentiles rank against."""
    lines = season_lines(connection, season, resolve)
    cache = _table_cache(season)
    member = None if not division_one else {team_key(team) for team in division_one}
    key = ('table', None if member is None else frozenset(member))
    if key in cache:
        return cache[key]
    table = {team: season_measures(rows) for team, rows in lines.items()
             if len(rows) >= MIN_GAMES and (member is None or team_key(team) in member)}
    with _lock:
        cache[key] = table
    return table


def _rank(table, key, value, direction):
    """(percentile 0-100 where higher is better, rank where 1 is best, teams ranked). Style measures rank high-to-low."""
    values = [row.get(key) for row in table.values() if row.get(key) is not None]
    if value is None or not values:
        return None, None, len(values)
    better = sum(1 for v in values if (v < value if direction < 0 else v > value))
    below = sum(1 for v in values if (v > value if direction < 0 else v < value))
    ties = len(values) - better - below
    percentile = 100 * (below + 0.5 * ties) / len(values)
    return round(percentile), better + 1, len(values)


# ------------------------------------------------------------------ the March read

PHRASES = {  # (strength, concern) sentence fragments.
    'ortg': ('scores efficiently', 'struggles to score efficiently'), 'drtg': ('defends at a high level', 'leaks points on defense'),
    'efg': ('makes shots', 'does not make enough shots'), 'tov': ('protects the ball', 'turns the ball over'),
    'orb': ('owns the offensive glass', 'rarely gets second chances'), 'ftr': ('gets to the line', 'rarely gets to the line'),
    'ft_pct': ('makes its free throws', 'misses free throws'), 'three_pct': ('shoots it well from three', 'shoots poorly from three'),
    'opp_efg': ('contests every shot', 'allows good looks'), 'forced_tov': ('forces turnovers', 'rarely forces turnovers'),
    'dreb': ('finishes defensive possessions with the rebound', 'gives up offensive rebounds'),
    'opp_ftr': ('defends without fouling', 'fouls too much'), 'transition_diff': ('wins in transition', 'gets beaten in transition'),
    'late_net': ('closes games', 'fades late in close games'), 'consistency': ('shows up every night', 'swings wildly game to game'),
}


def _identity(off, deff):
    if off is None or deff is None:
        return None
    if off >= 80 and deff >= 80:
        return 'Two-way contender'
    if off >= 80:
        return 'Offense-first' if deff < 55 else 'Offense-led'
    if deff >= 80:
        return 'Defense-first' if off < 55 else 'Defense-led'
    if off <= 25 and deff <= 25:
        return 'Below average on both ends'
    return 'Balanced' if abs(off - deff) < 20 else ('Leans on its offense' if off > deff else 'Leans on its defense')


IDENTITY_PHRASE = {
    'Two-way contender': 'a two-way contender', 'Offense-first': 'an offense-first team', 'Offense-led': 'an offense-led team',
    'Defense-first': 'a defense-first team', 'Defense-led': 'a defense-led team', 'Below average on both ends': 'a team below average on both ends',
    'Balanced': 'a balanced team', 'Leans on its offense': 'a team that leans on its offense', 'Leans on its defense': 'a team that leans on its defense',
}


def _tags(p, m):
    """Up to five identity tags, most telling first. ``p`` maps measure → percentile (higher = better; style: higher = more)."""
    tags = []
    identity = _identity(p.get('off'), p.get('def'))
    if identity:
        tags.append(identity)
    if (p.get('pace') or 50) >= 80:
        tags.append('Up-tempo')
    elif (p.get('pace') or 50) <= 20:
        tags.append('Slow, half-court')
    if (p.get('orb') or 0) >= 75 and (p.get('forced_tov') or 0) >= 75:
        tags.append('Extra-possession machine')
    elif (p.get('orb') or 0) >= 80:
        tags.append('Crashes the offensive glass')
    elif (p.get('forced_tov') or 0) >= 80:
        tags.append('Turnover-forcing defense')
    if (p.get('three_rate') or 0) >= 80:
        tags.append('Boom-or-bust from three' if (p.get('three_swing') or 0) >= 70 or (p.get('three_pct') or 50) < 45 else 'Three-point heavy')
    elif (p.get('rim_share') or 0) >= 80:
        tags.append('Rim pressure')
    elif (p.get('mid_share') or 0) >= 85:
        tags.append('Mid-range heavy')
    if (p.get('ftr') or 0) >= 85:
        tags.append('Lives at the line')
    if (m.get('top_share') or 0) >= 30:
        tags.append('Star-driven')
    elif (p.get('bench') or 0) >= 85:
        tags.append('Deep bench')
    return tags[:5]


def _status(value, good, bad):
    return 'strength' if value >= good else 'concern' if value <= bad else 'watch'


def _checklist(p, m, kenpom, resume, players, lines):
    items = []
    if kenpom and kenpom.get('off_rank') and kenpom.get('def_rank'):
        off, deff = kenpom['off_rank'], kenpom['def_rank']
        status = 'strength' if off <= 25 and deff <= 40 else 'concern' if off > 100 or deff > 100 else 'watch'
        items.append(dict(key='balance', label='Title-contender balance', status=status,
                          value=f'Off #{off} · Def #{deff}', note='Benchmark: top-25 adjusted offense and top-40 adjusted defense'))
    elif p.get('off') is not None and p.get('def') is not None:
        status = 'strength' if p['off'] >= 90 and p['def'] >= 85 else 'concern' if min(p['off'], p['def']) <= 30 else 'watch'
        items.append(dict(key='balance', label='Two-way balance', status=status,
                          value=f"Off {ordinal(p['off'])} · Def {ordinal(p['def'])} pct", note='Saved-game efficiency, not schedule-adjusted'))
    if kenpom and kenpom.get('tempo') is not None and kenpom.get('net') is not None:
        tempo, net = kenpom['tempo'], kenpom['net']
        required = TRAPEZOID['floor'] + TRAPEZOID['slope'] * max(0, TRAPEZOID['slow'] - tempo, tempo - TRAPEZOID['fast'])
        gap = net - required
        status = 'strength' if gap >= 0 else 'watch' if gap >= -TRAPEZOID['near'] else 'concern'
        items.append(dict(key='trapezoid', label='Pace-and-margin trapezoid', status=status,
                          value=f'{_signed(net)} at {tempo:.1f} tempo',
                          note=f'Needs {_signed(required)} at that pace · {"clears by" if gap >= 0 else "short by"} {abs(gap):.1f}'))
    if p.get('tov') is not None:
        items.append(dict(key='tov', label='Ball security', status=_status(p['tov'], 70, 30),
                          value=f"{m['tov']:.1f} TO% · {ordinal(p['tov'])} pct", note='Tournament defenses punish live-ball turnovers'))
    if m.get('ft_pct') is not None:
        late = f" · late {m['late_ft_pct']:.0f}% on {int(m['late_fta'])}" if m.get('late_fta') else ''
        items.append(dict(key='ft', label='Closing at the line', status='strength' if m['ft_pct'] >= 75 else 'concern' if m['ft_pct'] < 68 else 'watch',
                          value=f"{m['ft_pct']:.1f} FT%{late}", note='Close March games are finished at the line'))
    if p.get('opp_efg') is not None:
        items.append(dict(key='defense', label='Defense that travels', status=_status(p['opp_efg'], 70, 30),
                          value=f"{m['opp_efg']:.1f} opp eFG% · {ordinal(p['opp_efg'])} pct", note='Shot defense holds up on neutral floors'))
    if p.get('three_rate') is not None and p.get('three_pct') is not None:
        heavy = p['three_rate'] >= 75
        status = ('concern' if p['three_pct'] < 50 else 'watch') if heavy else 'strength'
        items.append(dict(key='variance', label='Three-point variance', status=status,
                          value=f"{m['three_rate']:.0f}% of shots from three · {m['three_pct']:.1f}%",
                          note='Heavy three volume widens the range of outcomes' if heavy else 'Not dependent on the three'))
    close = [line for line in lines if abs(line['margin']) <= 5 or line['overtime']]
    if len(close) >= 2:
        wins, losses = _record(close)
        status = 'strength' if wins / len(close) >= 0.6 and (m.get('late_net') or 0) >= 0 else 'concern' if wins / len(close) <= 0.34 else 'watch'
        items.append(dict(key='close', label='Close games', status=status, value=f'{wins}-{losses} within 5',
                          note=f"Final-5 margin {_signed(m.get('late_net'))} per close game" if m.get('late_net') is not None else 'Within five points or overtime'))
    else:
        items.append(dict(key='close', label='Close games', status='unknown', value=f'{len(close)} so far', note='Not tested in a one-possession game yet'))
    road = [line for line in lines if line['venue'] != 'home']
    if road:
        wins, losses = _record(road)
        net = _mean([line['net'] for line in road])
        status = 'strength' if wins / len(road) >= 0.65 and (net or 0) > 0 else 'concern' if wins / len(road) < 0.4 else 'watch'
        items.append(dict(key='road', label='Away from home', status=status, value=f'{wins}-{losses} road and neutral',
                          note=f'Net {_signed(net)} per 100 away from home' if net is not None else ''))
    top = resume.get('tiers', {}).get('top 50') or [0, 0]
    top100 = resume.get('tiers', {}).get('top 100') or [0, 0]
    if sum(top100):
        status = 'strength' if top[0] >= 2 or (sum(top) and top[0] / sum(top) >= 0.5) else 'concern' if top100[0] == 0 else 'watch'
        items.append(dict(key='quality', label='Quality wins', status=status, value=f'{top[0]}-{top[1]} vs top 50 · {top100[0]}-{top100[1]} vs top 100',
                          note='Current KenPom ranks of opponents'))
    else:
        items.append(dict(key='quality', label='Quality wins', status='unknown', value='No top-100 games yet', note='The schedule has not tested it'))
    if players:
        leader = max(players, key=lambda row: row['points'] or 0)
        share = m.get('top_share') or 0
        thin = (p.get('bench') or 50) <= 20
        status = 'watch' if share >= 30 or thin else 'strength'
        note = ('One cold night can sink a star-driven team' if share >= 30 else
                f"Thin bench: {m['bench']:.1f} bench points per game" if thin and m.get('bench') is not None else 'Scoring spread across the rotation')
        items.append(dict(key='depth', label='Star reliance', status=status, value=f"{leader['player']} {leader['points']:.1f} ppg · top share {share:.0f}%",
                          note=note))
    if p.get('consistency') is not None:
        items.append(dict(key='consistency', label='Consistency', status=_status(p['consistency'], 65, 25),
                          value=f"±{m['consistency']:.1f} net per game · {ordinal(p['consistency'])} pct", note='Single elimination rewards a high floor'))
    return items


FORMULA = (  # key, label, direction for "good", reader for one game line.
    ('efg', 'eFG%', 1, lambda line: _ratio((line['us']['fgm'] or 0) + 0.5 * (line['us']['fg3m'] or 0), line['us']['fga'])),
    ('tov', 'TO%', -1, lambda line: _ratio(line['us']['tov_count'], line['poss'])),
    ('orb', 'OREB%', 1, lambda line: _ratio(line['us']['orb_count'], (line['us']['orb_count'] or 0) + (line['them']['drb'] or 0))),
    ('ftr', 'FT rate', 1, lambda line: _ratio(line['us']['fta'], line['us']['fga'])),
    ('three_pct', '3P%', 1, lambda line: _ratio(line['us']['fg3m'], line['us']['fg3a'])),
    ('opp_efg', 'Opp eFG%', -1, lambda line: _ratio((line['them']['fgm'] or 0) + 0.5 * (line['them']['fg3m'] or 0), line['them']['fga'])),
    ('forced_tov', 'Forced TO%', 1, lambda line: _ratio(line['them']['tov_count'], line['opp_poss'])),
    ('opp_ftr', 'Opp FT rate', -1, lambda line: _ratio(line['them']['fta'], line['them']['fga'])),
    ('pace', 'Possessions', 0, lambda line: line['poss']),
)


def _formula(lines):
    """What separates the team's best games from its worst: the measures with the largest standardized gap,
    and its record on each side of the leading measure's median."""
    if len(lines) < 4:
        return None
    ordered = sorted(lines, key=lambda line: -(line['net'] if line['net'] is not None else line['margin']))
    half = len(ordered) // 2
    best, worst = ordered[:half], ordered[-half:]
    drivers = []
    for key, label, direction, read in FORMULA:
        values = [read(line) for line in lines]
        sd = _sd(values)
        top, bottom = _mean([read(line) for line in best]), _mean([read(line) for line in worst])
        if not sd or top is None or bottom is None:
            continue
        effect = (top - bottom) / sd
        if direction and effect * direction < 0:
            continue  # Moves the wrong way in good games: noise, not a formula.
        drivers.append(dict(key=key, label=label, best=_r(top), worst=_r(bottom), effect=round(abs(effect), 2), direction=direction))
    drivers.sort(key=lambda row: -row['effect'])
    drivers = drivers[:3]
    if drivers:
        lead = drivers[0]
        read = next(item[3] for item in FORMULA if item[0] == lead['key'])
        cut = statistics.median(v for v in (read(line) for line in lines) if v is not None)
        # Style measures (pace) have no right answer: the good side is whichever side the best games sit on.
        lower = lead['direction'] < 0 or (lead['direction'] == 0 and lead['best'] < lead['worst'])
        on = [line for line in lines if read(line) is not None and (read(line) <= cut if lower else read(line) >= cut)]
        off = [line for line in lines if read(line) is not None and line not in on]
        lead['threshold'] = dict(cut=_r(cut), side='at or under' if lower else 'at or over',
                                 on=dict(record=_record(on), margin=_r(_mean([line['margin'] for line in on]))),
                                 off=dict(record=_record(off), margin=_r(_mean([line['margin'] for line in off]))))
    basis = 'wins against losses' if all(line['won'] for line in best) and not any(line['won'] for line in worst) else 'best half of games against worst half'
    return dict(basis=basis, games=half, drivers=drivers)


def _tier(rank):
    if rank is None:
        return 'unrated'
    return 'top 25' if rank <= 25 else 'top 50' if rank <= 50 else 'top 100' if rank <= 100 else 'top 200' if rank <= 200 else 'outside the top 200'


def _resume(lines, ranks):
    def rank_of(line):
        current = ranks.get(team_key(line['opponent'])) if ranks else None
        return current or line['opp_rank_then']
    split = {venue: _record([line for line in lines if line['venue'] == venue]) for venue in ('home', 'away', 'neutral')}
    tiers = {}
    for name, cap in (('top 25', 25), ('top 50', 50), ('top 100', 100)):
        tiers[name] = _record([line for line in lines if (rank_of(line) or 999) <= cap])
    rated = [(rank_of(line), line) for line in lines if rank_of(line)]
    wins = sorted((pair for pair in rated if pair[1]['won']), key=lambda pair: pair[0])
    losses = sorted((pair for pair in rated if not pair[1]['won']), key=lambda pair: -pair[0])
    lined = [line for line in lines if line['expected'] is not None]
    covers = sum(1 for line in lined if line['margin'] > line['expected'])

    def game(pair):
        rank, line = pair
        return dict(opponent=line['opponent'], rank=int(rank), venue=line['venue'], date=line['date'],
                    score=f"{int(line['points'])}-{int(line['allowed'])}")
    unrated = sum(1 for line in lines if not rank_of(line))
    return dict(record=_record(lines), venues=split, tiers=tiers, best_win=game(wins[0]) if wins else None,
                worst_loss=game(losses[0]) if losses else None, line=dict(games=len(lined), covers=covers) if lined else None,
                close=_record([line for line in lines if abs(line['margin']) <= 5 or line['overtime']]), unrated=unrated)


def _players(lines):
    totals = {}
    for line in lines:
        for row in line['players']:
            if not row['minutes']:
                continue
            p = totals.setdefault(row['player'], defaultdict(float, player=row['player']))
            p['games'] += 1
            p['starts'] += 1 if row['starter'] else 0
            for key in ('minutes', 'points', 'rebounds', 'assists', 'game_score', 'late_points'):
                p[key] += row[key] or 0
            if row['ts'] is not None:
                p['ts_weighted'] += row['ts'] * row['minutes']
                p['ts_minutes'] += row['minutes']
            if row['usage'] is not None:
                p['usage_weighted'] += row['usage'] * row['minutes']
                p['usage_minutes'] += row['minutes']
            for key in ('on_pm', 'on_min', 'off_pm', 'off_min'):
                p[key] += row[key] or 0
    games = len(lines)
    team_late = sum(p['late_points'] for p in totals.values()) or 0
    out = []
    for p in totals.values():
        on40 = 40 * p['on_pm'] / p['on_min'] if p['on_min'] >= 20 else None
        off40 = 40 * p['off_pm'] / p['off_min'] if p['off_min'] >= 20 else None
        out.append(dict(player=p['player'], games=int(p['games']), starts=int(p['starts']), minutes=_r(p['minutes'] / p['games']),
                        points=_r(p['points'] / p['games']), rebounds=_r(p['rebounds'] / p['games']), assists=_r(p['assists'] / p['games']),
                        game_score=_r(p['game_score'] / p['games']), ts=_r(p['ts_weighted'] / p['ts_minutes']) if p['ts_minutes'] else None,
                        usage=_r(p['usage_weighted'] / p['usage_minutes']) if p['usage_minutes'] else None,
                        late_points=int(p['late_points']), late_share=_r(100 * p['late_points'] / team_late) if team_late else None,
                        on_40=_r(on40), on_off_40=_r(on40 - off40) if on40 is not None and off40 is not None else None,
                        total_minutes=p['minutes']))
    out.sort(key=lambda row: -row['total_minutes'])
    rotation = [row for row in out if row['games'] >= max(1, games // 3)][:9] or out[:9]
    # Roles: each tag goes to one player, so the table points at who matters for what.
    def give(tag, candidates, score):
        candidates = [row for row in candidates if score(row) is not None]
        if candidates:
            max(candidates, key=score).setdefault('roles', []).append(tag)
    regulars = [row for row in rotation if (row['minutes'] or 0) >= 15]
    give('Leading scorer', rotation, lambda row: row['points'])
    give('Engine', regulars, lambda row: row['usage'])
    give('Closer', [row for row in rotation if row['late_points'] >= 4], lambda row: row['late_points'])
    give('Biggest on/off', [row for row in regulars if row['on_off_40'] is not None], lambda row: row['on_off_40'])
    give('Spark off the bench', [row for row in rotation if row['starts'] < row['games'] / 2 and (row['minutes'] or 0) >= 10], lambda row: row['game_score'])
    give('Efficient finisher', [row for row in regulars if (row['usage'] or 0) >= 15], lambda row: row['ts'])
    for row in rotation:
        row.pop('total_minutes', None)
        row.setdefault('roles', [])
    return rotation


def _units(lines):
    units = {}
    for line in lines:
        for unit in line['units']:
            entry = units.setdefault(tuple(unit['players']), defaultdict(float))
            entry['games'] += 1
            for key in ('minutes', 'plus_minus', 'possessions', 'points_for', 'points_against'):
                entry[key] += unit[key]
    closing = defaultdict(int)
    for line in lines:
        if line['closing']:
            closing[tuple(line['closing'])] += 1
    rows = [dict(players=list(players), games=int(u['games']), minutes=_r(u['minutes']), plus_minus=int(u['plus_minus']),
                 net_per_100=_r(100 * (u['points_for'] - u['points_against']) / u['possessions']) if u['possessions'] >= 10 else None,
                 closing=closing.get(players, 0))
            for players, u in units.items() if u['minutes'] >= 8]
    rows.sort(key=lambda row: -row['minutes'])
    return rows[:4]


def _thesis(team, identity, strengths, concerns, kenpom):
    rank = f" (KenPom #{kenpom['rank']})" if kenpom and kenpom.get('rank') else ''
    lead = f'{team}{rank} is {IDENTITY_PHRASE.get(identity, "still taking shape")}'
    if strengths:
        lead += f' that {PHRASES[strengths[0]["key"]][0]}'
        if len(strengths) > 1:
            lead += f' and {PHRASES[strengths[1]["key"]][0]}'
    lead += '.'
    if concerns:
        lead += f' The March question: it {PHRASES[concerns[0]["key"]][1]}'
        lead += f' ({concerns[0]["value"]}, #{concerns[0]["rank"]} of {concerns[0]["of"]}).'
    return lead


# Measures that say the same thing twice: only the stronger of each pair is listed.
OVERLAP = ({'ortg', 'efg'}, {'drtg', 'opp_efg'})


def _distinct(items, limit=3):
    out = []
    for item in items:
        if any(item['key'] in pair and any(other['key'] in pair for other in out) for pair in OVERLAP):
            continue
        out.append(item)
    return out[:limit]


def team_profile(connection, season, team, *, resolve=None, division_one=None, kenpom=None, ranks=None):
    """The chapter's season profile. ``kenpom``: the team's latest snapshot; ``ranks``: team_key → current KenPom rank."""
    lines = season_lines(connection, season, resolve).get(team) or []
    if not lines:
        return dict(team=team, season=season, games=0)
    table = season_table(connection, season, resolve, division_one)
    m = season_measures(lines)
    measures, percentiles = {}, {}
    for key, (label, direction) in MEASURES.items():
        pct, rank, of = _rank(table, key, m.get(key), direction or 1)
        measures[key] = dict(label=label, value=_r(m.get(key), 2 if key in ('consistency',) else 1), pct=pct, rank=rank, of=of,
                             direction=direction, median=_r(statistics.median([row[key] for row in table.values() if row.get(key) is not None]))
                             if any(row.get(key) is not None for row in table.values()) else None)
        percentiles[key] = pct
    ranked = len(lines) >= MIN_GAMES
    percentiles['off'] = (100 - round(100 * (kenpom['off_rank'] - 1) / 364)) if kenpom and kenpom.get('off_rank') else percentiles.get('ortg')
    percentiles['def'] = (100 - round(100 * (kenpom['def_rank'] - 1) / 364)) if kenpom and kenpom.get('def_rank') else percentiles.get('drtg')
    strengths, concerns = [], []
    if ranked:
        candidates = [dict(key=key, label=measures[key]['label'], pct=measures[key]['pct'], rank=measures[key]['rank'], of=measures[key]['of'],
                           value=_format(key, m.get(key)))
                      for key in PHRASES if measures.get(key, {}).get('pct') is not None]
        strengths = _distinct(sorted((c for c in candidates if c['pct'] >= 70), key=lambda c: -c['pct']))
        concerns = _distinct(sorted((c for c in candidates if c['pct'] <= 30), key=lambda c: c['pct']))
    players = _players(lines)
    resume = _resume(lines, ranks)
    identity = _identity(percentiles.get('off'), percentiles.get('def'))
    dependency = None
    if players:
        leader = next((row for row in players if 'Biggest on/off' in row['roles']), None)
        if leader and leader['on_off_40'] is not None:
            dependency = dict(player=leader['player'], on_off_40=leader['on_off_40'], on_40=leader['on_40'])
    log = []
    for line in lines:
        current = ranks.get(team_key(line['opponent'])) if ranks else None
        log.append(dict(date=line['date'], opponent=line['opponent'], venue=line['venue'], won=line['won'],
                        score=f"{int(line['points'])}-{int(line['allowed'])}", margin=line['margin'], net=_r(line['net']),
                        rank=current or line['opp_rank_then'], expected=line['expected'], overtime=line['overtime']))
    return dict(team=team, season=season, games=len(lines), ranked=ranked, min_games=MIN_GAMES, population=len(table),
                record=_record(lines), measures=measures, percentiles=percentiles,
                tags=_tags(percentiles, m) if ranked else [], identity=identity,
                thesis=_thesis(team, identity, strengths, concerns, kenpom) if ranked else None,
                strengths=strengths, concerns=concerns,
                checklist=_checklist(percentiles, m, kenpom, resume, players, lines) if ranked else [],
                formula=_formula(lines), resume=resume, players=players, units=_units(lines), dependency=dependency,
                log=log, late=dict(net=_r(m.get('late_net')), games=m.get('late_games'), ft_pct=_r(m.get('late_ft_pct')), fta=m.get('late_fta')),
                halves=dict(first=_r(m.get('first_half')), second=_r(m.get('second_half'))),
                line=dict(margin=_r(m.get('vs_line')), games=m.get('vs_line_games')))


def _format(key, value):
    if value is None:
        return '—'
    if key in ('ortg', 'drtg'):
        return f'{value:.1f} per 100'
    if key in ('transition_diff', 'late_net'):
        return f'{_signed(value)} per game'
    if key == 'consistency':
        return f'±{value:.1f} net'
    return f'{value:.1f}%'
