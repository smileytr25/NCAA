"""Who is on the floor: stints and their roll-ups.

Period 1 starts with the box-score starters. Later periods infer their five
from who acts (or is subbed out) before being subbed in, topped up from the
previous period's closing five. Substitutions that share one game second are
applied together, so a mid-batch count never looks like four or six players.

A stint is an unchanged ten-man segment. Any stint with a team count other
than five makes that team's lineup metrics unreliable; they are dropped, not
estimated.
"""
from itertools import combinations

from utility.analytics.common import computes, scaled
from utility.analytics.pbp import period_length, period_start, when


def _period_starters(events, period, team, previous, players):
    first = {}
    for event in events:
        if event['period'] != period:
            continue
        for pid, role in _appearances(event):
            if players.get(pid, {}).get('team') == team and pid not in first:
                first[pid] = role
    started = [pid for pid, role in first.items() if role != 'sub_in']
    if len(started) > 5:
        return None
    for pid in previous:
        if len(started) == 5:
            break
        if pid not in started and first.get(pid) != 'sub_in':
            started.append(pid)
    return started if len(started) == 5 else None


def _appearances(event):
    found = []
    if event.get('player'):
        found.append((event['player'], event['kind']))
    for key in ('assist', 'stolen_by', 'blocked_by'):
        if event.get(key):
            found.append((event[key], 'action'))
    return found


def track(parsed, possessions):
    """Return ``dict(stints, unreliable, problems)``; also stamps ``stint`` on
    every event and possession."""
    events, players = parsed['events'], parsed['players']
    teams = list(parsed['final'])
    problems = {team: [] for team in teams}
    on = {team: list(parsed['starters'].get(team, [])) for team in teams}
    for team in teams:
        if len(on[team]) != 5:
            problems[team].append(f'{len(on[team])} starters listed in the box score')
    stints = []

    def start_stint(elapsed, period):
        if stints and stints[-1]['end'] is None:
            stints[-1]['end'] = elapsed
        stints.append(dict(start=elapsed, end=None, period=period, lineup={t: tuple(sorted(on[t])) for t in teams},
                           points={t: 0 for t in teams}, possessions={t: 0 for t in teams}))

    period = None
    index = 0
    while index < len(events):
        event = events[index]
        if event['period'] != period:
            if period is not None:
                for team in teams:
                    starters = _period_starters(events, event['period'], team, on[team], players)
                    if starters is None:
                        problems[team].append(f'could not determine who started {event["period"]}')
                    else:
                        on[team] = starters
            period = event['period']
            start_stint(period_start(period), period)
        if event.get('handled'):
            index += 1
            continue
        if event['kind'] in ('sub_in', 'sub_out'):
            batch = [i for i in range(index, len(events)) if events[i]['elapsed'] == event['elapsed']
                     and events[i]['period'] == period and events[i]['kind'] in ('sub_in', 'sub_out')]
            on = _apply_batch(on, [events[i] for i in batch], players, problems)
            for i in batch:
                events[i]['handled'] = True
            for team in teams:
                if len(on[team]) != 5:
                    problems[team].append(f'{len(on[team])} players on the floor after substitutions at '
                                          f'{when(event["period"], event["clock"])}')
            if stints[-1]['lineup'] != {t: tuple(sorted(on[t])) for t in teams}:
                start_stint(event['elapsed'], period)
            index += 1
            continue
        event['stint'] = len(stints) - 1
        if event['kind'] in ('shot', 'ft') and event['team'] in stints[-1]['points']:
            stints[-1]['points'][event['team']] += event['points']
        index += 1
    if stints:
        last = events[-1]['period'] if events else 2
        stints[-1]['end'] = period_start(last) + period_length(last)
    for event in events:
        event.pop('handled', None)
    for stint in stints:
        stint['seconds'] = max(0, stint['end'] - stint['start'])
    for number, possession in enumerate(possessions):
        first = events[possession['events'][0]] if possession['events'] else None
        stint = first.get('stint') if first else None
        possession['stint'] = stint
        if stint is not None:
            stints[stint]['possessions'][possession['offense']] += 1
    unreliable = set()
    for team in teams:
        for stint in stints:
            if (stint['seconds'] > 0 or any(stint['points'].values())) and len(stint['lineup'][team]) != 5:
                unreliable.add(team)
        if problems[team]:
            unreliable.add(team)
    # Zero-second stints stay so event['stint'] indexes line up; roll-ups skip them.
    return dict(stints=stints, unreliable=sorted(unreliable), problems={t: p[:5] for t, p in problems.items() if p})


def _empty(stint):
    return not stint['seconds'] and not any(stint['points'].values()) and not any(stint['possessions'].values())


def _apply_batch(on, batch, players, problems):
    """Apply one second's substitutions in feed order; when that order is
    inconsistent, try every exit before every entry. Problems are recorded
    only when neither order works."""
    orders = (batch, [e for e in batch if e['kind'] == 'sub_out'] + [e for e in batch if e['kind'] == 'sub_in'])
    attempts = []
    for order in orders:
        trial = {team: list(players_on) for team, players_on in on.items()}
        found = {team: [] for team in on}
        for event in order:
            _sub(trial, event, 'out' if event['kind'] == 'sub_out' else 'in', players, found)
        clean = not any(found.values()) and all(len(trial[team]) == 5 for team in trial)
        if clean:
            return trial
        attempts.append((trial, found))
    trial, found = attempts[0]
    for team, items in found.items():
        problems[team].extend(items)
    return trial


def _sub(on, event, direction, players, problems):
    pid = event.get('player')
    team = players.get(pid, {}).get('team') or event.get('team')
    if team not in on or not pid:
        return
    if direction == 'out':
        if pid in on[team]:
            on[team].remove(pid)
        else:
            problems[team].append(f'{players.get(pid, {}).get("name", pid)} subbed out while not on the floor '
                                  f'({when(event["period"], event["clock"])})')
    elif pid not in on[team]:
        on[team].append(pid)
    else:
        problems[team].append(f'{players.get(pid, {}).get("name", pid)} subbed in while already on the floor '
                              f'({when(event["period"], event["clock"])})')


def _blank():
    return dict(seconds=0, points_for=0, points_against=0, off_poss=0, def_poss=0, stints=0)


def _add(row, stint, team, opponent):
    row['seconds'] += stint['seconds']
    row['points_for'] += stint['points'][team]
    row['points_against'] += stint['points'][opponent]
    row['off_poss'] += stint['possessions'][team]
    row['def_poss'] += stint['possessions'][opponent]
    row['stints'] += 1


def finish(row):
    poss = (row['off_poss'] + row['def_poss']) / 2
    row['plus_minus'] = row['points_for'] - row['points_against']
    row['minutes'] = round(row['seconds'] / 60, 1)
    row['possessions'] = poss
    row['net_per_100'] = round(100 * row['plus_minus'] / poss, 1) if poss else None
    row['off_per_100'] = round(100 * row['points_for'] / row['off_poss'], 1) if row['off_poss'] else None
    row['def_per_100'] = round(100 * row['points_against'] / row['def_poss'], 1) if row['def_poss'] else None
    return row


def rollup(stints, team, opponent, size):
    """Aggregate every ``size``-player group of ``team`` across stints."""
    groups = {}
    for stint in stints:
        if _empty(stint):
            continue
        for group in combinations(stint['lineup'][team], size):
            _add(groups.setdefault(group, _blank()), stint, team, opponent)
    return {group: finish(row) for group, row in groups.items()}


def on_off(stints, team, opponent):
    total = _blank()
    for stint in stints:
        if not _empty(stint):
            _add(total, stint, team, opponent)
    finish(dict(total))
    result = {}
    for (pid,), on in rollup(stints, team, opponent, 1).items():
        off = {key: total[key] - on[key] for key in ('seconds', 'points_for', 'points_against', 'off_poss', 'def_poss')}
        off['stints'] = 0
        result[pid] = dict(on=on, off=finish(off))
    return result, finish(total)


def together_apart(stints, team, opponent, pair):
    """Pair together, each player without the other."""
    a, b = pair
    rows = dict(together=_blank(), a_only=_blank(), b_only=_blank())
    for stint in stints:
        if _empty(stint):
            continue
        lineup = stint['lineup'][team]
        key = 'together' if a in lineup and b in lineup else 'a_only' if a in lineup else 'b_only' if b in lineup else None
        if key:
            _add(rows[key], stint, team, opponent)
    return {key: finish(row) for key, row in rows.items()}


# ------------------------------------------------------------------ metrics

def _names(G, group):
    return ', '.join(G.name(pid) for pid in sorted(group, key=G.name))


def _row_text(row):
    net = f', {row["net_per_100"]:+.1f} per 100' if row.get('net_per_100') is not None else ''
    return f'{row["plus_minus"]:+d} in {row["minutes"]:.1f} minutes{net}'


def _value(G, group, row):
    return dict(players=[G.name(pid) for pid in group], plus_minus=row['plus_minus'], minutes=row['minutes'],
                net_per_100=row['net_per_100'], possessions=row['possessions'], points_for=row['points_for'],
                points_against=row['points_against'])


@computes('lineups.onoff', needs=('pbp', 'lineups'))
def onoff_metrics(G, M):
    for team in G.teams:
        rows, total = on_off(G.stints, team, G.opp(team))
        for pid, row in sorted(rows.items(), key=lambda item: -item[1]['on']['seconds']):
            name, on, off = G.name(pid), row['on'], row['off']
            text = f'{name}: {_row_text(on)} on the floor; {_row_text(off)} off it'
            swing = (on['net_per_100'] or 0) - (off['net_per_100'] or 0) if off['possessions'] >= 10 else 0
            M.add('lineups.onoff', ['onoff', G.side(team), name], f'{name} on/off', text,
                  dict(on_pm=on['plus_minus'], on_min=on['minutes'], on_net_per_100=on['net_per_100'],
                       off_pm=off['plus_minus'], off_min=off['minutes'], off_net_per_100=off['net_per_100']),
                  team=team, player=name, sample=dict(minutes=on['minutes'], possessions=on['possessions']),
                  salience=max(scaled(on['plus_minus'], 20), scaled(swing, 60) * .9))


def _ranked(rows, minimum):
    eligible = [(group, row) for group, row in rows.items() if row['minutes'] >= minimum]
    best = sorted(eligible, key=lambda item: (-item[1]['plus_minus'], -item[1]['minutes']))
    return best[:3], [item for item in best[::-1][:2] if item[1]['plus_minus'] < 0 and item not in best[:3]]


@computes('lineups.units', 'lineups.pairs', 'lineups.trios', needs=('pbp', 'lineups'))
def groups(G, M):
    for team in G.teams:
        side = G.side(team)
        for key, size, minimum, word in (('lineups.units', 5, 2, 'unit'), ('lineups.pairs', 2, 3, 'pair'),
                                         ('lineups.trios', 3, 3, 'trio')):
            rows = rollup(G.stints, team, G.opp(team), size)
            best, worst = _ranked(rows, minimum)
            picks = [('best', g, r) for g, r in best] + [('worst', g, r) for g, r in worst]
            if size == 5 and rows:
                most = max(rows.items(), key=lambda item: item[1]['seconds'])
                if most[0] not in [g for _, g, _ in picks]:
                    picks.append(('most used', most[0], most[1]))
            for rank, (kind, group, row) in enumerate(picks, 1):
                M.add(key, [word, side, kind, rank], f'{team} {kind} {word}',
                      f'{team} {word} {_names(G, group)}: {_row_text(row)}', dict(_value(G, group, row), kind=kind),
                      team=team, sample=dict(minutes=row['minutes'], possessions=row['possessions']),
                      salience=scaled(row['plus_minus'], 12) * (.9 if size == 5 else .7))


@computes('lineups.synergy', needs=('pbp', 'lineups'))
def synergy(G, M):
    for team in G.teams:
        pairs = rollup(G.stints, team, G.opp(team), 2)
        for group, row in sorted(pairs.items(), key=lambda item: -item[1]['seconds'])[:3]:
            split = together_apart(G.stints, team, G.opp(team), group)
            a, b = (G.name(pid) for pid in group)
            parts = [f'together {_row_text(split["together"])}']
            if split['a_only']['minutes']:
                parts.append(f'{a} without {b} {_row_text(split["a_only"])}')
            if split['b_only']['minutes']:
                parts.append(f'{b} without {a} {_row_text(split["b_only"])}')
            apart = [split[k]['net_per_100'] for k in ('a_only', 'b_only') if split[k]['possessions'] >= 5]
            gap = (split['together']['net_per_100'] or 0) - (sum(apart) / len(apart)) if apart else 0
            M.add('lineups.synergy', ['synergy', G.side(team), a, b], f'{a} and {b} together and apart',
                  f'{a} and {b}: ' + '; '.join(parts),
                  {k: dict(plus_minus=v['plus_minus'], minutes=v['minutes'], net_per_100=v['net_per_100'])
                   for k, v in split.items()},
                  team=team, sample=dict(minutes=split['together']['minutes']), salience=scaled(gap, 60) * .8)


@computes('lineups.starters_bench', 'lineups.closing', needs=('pbp', 'lineups'))
def starters_and_closers(G, M):
    for team in G.teams:
        opp, side = G.opp(team), G.side(team)
        starters = tuple(sorted((G.parsed or {}).get('starters', {}).get(team, [])))
        units = rollup(G.stints, team, opp, 5)
        start_row = units.get(starters)
        bench = dict(seconds=0, points_for=0, points_against=0, off_poss=0, def_poss=0, stints=0)
        for stint in G.stints:
            if sum(1 for pid in stint['lineup'][team] if pid not in starters) >= 3:
                for k, v in (('seconds', stint['seconds']), ('points_for', stint['points'][team]),
                             ('points_against', stint['points'][opp]), ('off_poss', stint['possessions'][team]),
                             ('def_poss', stint['possessions'][opp])):
                    bench[k] += v
        bench = finish(bench)
        parts = []
        if start_row:
            parts.append(f'starting five {_row_text(start_row)}')
        parts.append(f'lineups with three or more reserves {_row_text(bench)}')
        M.add('lineups.starters_bench', ['starters-bench', side], f'{team} starters against bench units',
              f'{team}: ' + '; '.join(parts),
              dict(starters=dict(plus_minus=start_row['plus_minus'], minutes=start_row['minutes']) if start_row else None,
                   bench=dict(plus_minus=bench['plus_minus'], minutes=bench['minutes'])),
              team=team, sample=dict(minutes=min(bench['minutes'], start_row['minutes'] if start_row else 0)),
              salience=scaled(bench['plus_minus'], 12) * .7)
        end = G.game_seconds
        window = end - 240
        seconds = {}
        for stint in G.stints:
            overlap = max(0, min(stint['end'], end) - max(stint['start'], window))
            for pid in stint['lineup'][team]:
                seconds[pid] = seconds.get(pid, 0) + overlap
        closers = tuple(sorted(sorted(seconds, key=lambda pid: -seconds[pid])[:5]))
        together = units.get(closers)
        late = sum(min(stint['end'], end) - max(stint['start'], window) for stint in G.stints
                   if stint['lineup'][team] == closers and stint['end'] > window)
        text = (f'{team} closed with {_names(G, closers)} ({late // 60}:{late % 60:02d} of the final 4 minutes as a five); '
                f'that five played {together["minutes"] if together else 0:.1f} minutes together all game')
        if together:
            text += f' ({together["plus_minus"]:+d})'
        M.add('lineups.closing', ['closing', side], f'{team} closing lineup', text,
              dict(players=[G.name(pid) for pid in closers], late_seconds=late,
                   game_minutes=together['minutes'] if together else 0,
                   plus_minus=together['plus_minus'] if together else None),
              team=team, salience=.6 if G.margin <= 8 else .3)


@computes('lineups.rotation', needs=('box', 'pbp', 'lineups'))
def rotation(G, M):
    from utility.analytics.players import minutes
    for team in G.teams:
        rows = G.box.get(team, [])
        size = sum(1 for r in rows if minutes(r) >= 5)
        history = G.player_history_games(team)
        usual = sum(sum(1 for r in g if minutes(r) >= 5) for g in history) / len(history) if history else None
        on, _ = on_off(G.stints, team, G.opp(team))
        top = sorted(on, key=lambda pid: -on[pid]['on']['seconds'])[:2]
        text = f'{team} used {size} players for 5+ minutes' + (f' vs {usual:.1f} per game before' if usual is not None else '')
        value = dict(rotation=size, usual=round(usual, 1) if usual is not None else None)
        if len(top) == 2:
            split = together_apart(G.stints, team, G.opp(team), tuple(top))
            neither = G.game_seconds - sum(split[k]['seconds'] for k in split)
            a, b = G.name(top[0]), G.name(top[1])
            text += (f'; top two by minutes {a} and {b} shared {split["together"]["minutes"]:.1f} minutes, {a} alone '
                     f'{split["a_only"]["minutes"]:.1f}, {b} alone {split["b_only"]["minutes"]:.1f}, neither {neither / 60:.1f}')
            value.update(top_two=[a, b], together=split['together']['minutes'], a_only=split['a_only']['minutes'],
                         b_only=split['b_only']['minutes'], neither=round(neither / 60, 1))
        M.add('lineups.rotation', ['rotation', G.side(team)], f'{team} rotation and stagger', text, value, team=team,
              sample=dict(games=len(history)), salience=scaled(size - (usual or size), 3) * .6)


def tables(G):
    """Full lineup tables for the Analytics tab (every unit, pair and trio)."""
    result = {}
    for team in G.teams:
        if not G.lineups_ok.get(team):
            continue
        opp = G.opp(team)
        on, total = on_off(G.stints, team, opp)
        result[team] = dict(
            onoff=sorted([dict(player=G.name(pid), on=_slim(row['on']), off=_slim(row['off'])) for pid, row in on.items()],
                         key=lambda r: -r['on']['minutes']),
            units=_table(G, rollup(G.stints, team, opp, 5)), pairs=_table(G, rollup(G.stints, team, opp, 2)),
            trios=_table(G, rollup(G.stints, team, opp, 3)))
    return result


def _slim(row):
    return {k: row[k] for k in ('plus_minus', 'minutes', 'net_per_100', 'possessions', 'points_for', 'points_against')}


def _table(G, rows):
    return sorted([dict(players=[G.name(pid) for pid in group], **_slim(row)) for group, row in rows.items()],
                  key=lambda r: (-r['minutes'], -r['plus_minus']))
