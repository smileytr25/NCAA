"""Split typed events into possessions.

A possession starts with the first offensive action (shot, free throw,
turnover or offensive rebound) by a team that does not have the ball, and ends
on a made field goal (after its and-one free throw, if any), a defensive
rebound, a turnover, the last free throw of a trip when it is made, or the end
of a period. Rebounds between free throws of one trip are dead balls, not
possession changes. Technical free throws belong to no possession.
"""
TRANSITION_SECONDS = 8


def split(events, teams):
    teams = tuple(teams)
    other = {teams[0]: teams[1], teams[1]: teams[0]}
    possessions, unattached = [], {team: 0 for team in teams}
    state = dict(current=None, last_end=0, last_kind='period_start', trip_open=False)

    def open_(team, event):
        state['current'] = dict(offense=team, defense=other[team], period=event['period'], start=state['last_end'],
                                start_kind=state['last_kind'], end=None, end_kind=None, points=0, events=[],
                                offensive_rebounds=0, second_chance_points=0, first_shot=None, and_one_pending=False)
        state['trip_open'] = False

    def close(event, kind):
        current = state['current']
        current.update(end=event['elapsed'], end_kind=kind, end_index=event['index'])
        possessions.append(current)
        state.update(current=None, last_end=event['elapsed'], last_kind=kind, trip_open=False)

    def ensure(team, event):
        current = state['current']
        if current is not None and current['offense'] != team:
            close(event, 'implicit')
        if state['current'] is None:
            open_(team, event)
        return state['current']

    for index, event in enumerate(events):
        kind, team = event['kind'], event['team']
        if kind == 'period_end':
            if state['current'] is not None:
                close(event, 'period_end')
            state.update(last_end=event['elapsed'], last_kind='period_start')
            continue
        if kind == 'ft' and event.get('technical'):
            if team in unattached:
                unattached[team] += event['points']
            event['possession'] = None
            continue
        if kind in ('shot', 'ft', 'turnover') and team in other:
            current = ensure(team, event)
            current['events'].append(index)
            event['possession'] = len(possessions)
            if kind == 'shot':
                current['points'] += event['points']
                if current['offensive_rebounds']:
                    current['second_chance_points'] += event['points']
                    event['second_chance'] = True
                if current['first_shot'] is None:
                    current['first_shot'] = index
                if event['made']:
                    if _and_one_follows(events, index, team):
                        current['and_one_pending'] = True
                    else:
                        close(event, 'made_fg')
            elif kind == 'ft':
                current['points'] += event['points']
                if current['offensive_rebounds']:
                    current['second_chance_points'] += event['points']
                    event['second_chance'] = True
                shot, of = event['trip']
                if shot < of:
                    state['trip_open'] = True
                else:
                    state['trip_open'] = False
                    current['and_one_pending'] = False
                    if event['made']:
                        close(event, 'ft')
            else:
                close(event, 'live_turnover' if event.get('live') else 'dead_turnover')
            continue
        if kind == 'rebound' and team in other:
            current = state['current']
            if current is None:
                event['offensive'] = event.get('espn_offensive')
                continue
            if state['trip_open']:
                event['offensive'] = None  # Dead ball between free throws of one trip.
                event['possession'] = len(possessions)
                current['events'].append(index)
                continue
            if team == current['offense']:
                event['offensive'] = True
                current['offensive_rebounds'] += 1
                current['events'].append(index)
                event['possession'] = len(possessions)
            else:
                event['offensive'] = False
                current['events'].append(index)
                event['possession'] = len(possessions)
                close(event, 'def_rebound')
            continue
        if state['current'] is not None:
            state['current']['events'].append(index)
            event['possession'] = len(possessions)
    if state['current'] is not None and events:
        close(events[-1], 'period_end')
    for possession in possessions:
        _transition(possession, events)
    return dict(possessions=possessions, unattached_points=unattached)


def _and_one_follows(events, index, team):
    elapsed = events[index]['elapsed']
    for later in events[index + 1:]:
        if later['elapsed'] != elapsed:
            return False
        if later['kind'] == 'ft' and later['team'] == team and later.get('and_one'):
            return True
        if later['kind'] in ('shot', 'turnover') or (later['kind'] == 'ft' and later['team'] != team):
            return False
    return False


def _transition(possession, events):
    """A transition shot comes within eight seconds of a steal or a defensive
    rebound; its points include an and-one free throw."""
    possession['transition'] = False
    possession['transition_points'] = 0
    first = possession['first_shot']
    if first is None or possession['start_kind'] not in ('live_turnover', 'def_rebound'):
        return
    shot = events[first]
    if shot['elapsed'] - possession['start'] > TRANSITION_SECONDS:
        return
    possession['transition'] = True
    shot['transition'] = True
    points = shot['points']
    for index in possession['events']:
        event = events[index]
        if event['kind'] == 'ft' and event.get('and_one') and index > first:
            points += event['points']
    possession['transition_points'] = points


def box_estimate(fga, orb, tov, fta):
    """Possessions from box totals: FGA - ORB + TO + 0.475 x FTA."""
    if None in (fga, orb, tov, fta):
        return None
    return fga - orb + tov + 0.475 * fta
