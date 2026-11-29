"""A game's live view from ESPN's summary feed: status, line score, team stats, box score and recent plays.

Everything is reoriented onto Courtside's away/home teams (ESPN's home/away can differ, at neutral sites
especially). ESPN's feed is unofficial, so every field is optional: a missing piece is left out, never guessed.
"""
from utility.espn_game_summary import _int, _plays

TEAM_STATS = (  # key in the feed -> our key
    ('fieldGoalsMade-fieldGoalsAttempted', 'fg'), ('fieldGoalPct', 'fg_pct'),
    ('threePointFieldGoalsMade-threePointFieldGoalsAttempted', 'three'), ('threePointFieldGoalPct', 'three_pct'),
    ('freeThrowsMade-freeThrowsAttempted', 'ft'), ('freeThrowPct', 'ft_pct'),
    ('totalRebounds', 'reb'), ('offensiveRebounds', 'oreb'), ('defensiveRebounds', 'dreb'), ('assists', 'ast'),
    ('steals', 'stl'), ('blocks', 'blk'), ('totalTurnovers', 'to'), ('fouls', 'pf'), ('pointsInPaint', 'paint'),
    ('fastBreakPoints', 'fast_break'), ('turnoverPoints', 'off_turnovers'), ('largestLead', 'largest_lead'),
)
PLAYER_STATS = {
    'minutes': 'min', 'points': 'pts', 'fieldGoalsMade-fieldGoalsAttempted': 'fg',
    'threePointFieldGoalsMade-threePointFieldGoalsAttempted': 'three', 'freeThrowsMade-freeThrowsAttempted': 'ft',
    'rebounds': 'reb', 'assists': 'ast', 'turnovers': 'to', 'steals': 'stl', 'blocks': 'blk',
    'offensiveRebounds': 'oreb', 'defensiveRebounds': 'dreb', 'fouls': 'pf',
}


def _competition(payload):
    try:
        return payload['header']['competitions'][0]
    except (KeyError, IndexError, TypeError):
        return {}


def _status(payload, live):
    status = (_competition(payload).get('status') or {})
    kind = status.get('type') or {}
    return dict(state=kind.get('state') or ('in' if live else None), name=kind.get('name'),
                completed=kind.get('completed') is True, detail=kind.get('shortDetail') or kind.get('detail'),
                period=_int(status.get('period')), clock=status.get('displayClock'))


def _teams(payload, mapped, away_team, home_team):
    """Our side ('away'/'home') -> the ESPN team id, colors, logo, line score and team stats."""
    side_of = {espn_id: ('away' if name == away_team else 'home') for espn_id, name in mapped['ids'].items()}
    teams = {}
    for competitor in _competition(payload).get('competitors') or []:
        team = competitor.get('team') or {}
        side = side_of.get(str(team.get('id')))
        if not side:
            continue
        logos = team.get('logos') or []
        teams[side] = dict(
            name=away_team if side == 'away' else home_team, espn_id=str(team['id']),
            abbreviation=team.get('abbreviation'), color=team.get('color'), alternate_color=team.get('alternateColor'),
            logo=team.get('logo') or (logos[0].get('href') if logos and isinstance(logos[0], dict) else None),
            score=_int(competitor.get('score')), record=next((r.get('summary') for r in competitor.get('record') or []
                                                              if isinstance(r, dict) and r.get('summary')), None),
            linescores=[_int((line or {}).get('displayValue')) for line in competitor.get('linescores') or []],
            stats={}, players=[])
    for group in ((payload.get('boxscore') or {}).get('teams') or []):
        side = side_of.get(str(((group or {}).get('team') or {}).get('id')))
        if side not in teams:
            continue
        team = group.get('team') or {}
        teams[side]['color'] = teams[side]['color'] or team.get('color')
        teams[side]['logo'] = teams[side]['logo'] or team.get('logo')
        values = {stat.get('name'): stat.get('displayValue') for stat in group.get('statistics') or [] if isinstance(stat, dict)}
        teams[side]['stats'] = {ours: values[theirs] for theirs, ours in TEAM_STATS if values.get(theirs) not in (None, '')}
    return teams, side_of


def _players(payload, teams, side_of):
    for group in ((payload.get('boxscore') or {}).get('players') or []):
        side = side_of.get(str(((group or {}).get('team') or {}).get('id')))
        if side not in teams:
            continue
        try:
            stats = group['statistics'][0]
            keys = stats['keys']
        except (KeyError, IndexError, TypeError):
            continue
        rows = []
        for athlete in stats.get('athletes') or []:
            person = (athlete or {}).get('athlete') or {}
            values = athlete.get('stats') or []
            if not person.get('displayName'):
                continue
            line = {PLAYER_STATS[key]: value for key, value in zip(keys, values) if key in PLAYER_STATS} if len(values) == len(keys) else {}
            rows.append(dict(id=str(person.get('id') or ''), name=person['displayName'], short=person.get('shortName'),
                             jersey=person.get('jersey'), position=(person.get('position') or {}).get('abbreviation'),
                             headshot=(person.get('headshot') or {}).get('href'), starter=athlete.get('starter') is True,
                             played=bool(line) and athlete.get('didNotPlay') is not True,
                             ejected=athlete.get('ejected') is True, **line))
        teams[side]['players'] = rows


def _scoring_run(plays):
    """The run still going at the end of ``plays`` (chronological, our scores): ``{side, points, against}``."""
    side, points, against, previous = None, 0, 0, None
    for play in plays:
        if previous is None:
            previous = play
            continue
        delta = {'away': play['away'] - previous['away'], 'home': play['home'] - previous['home']}
        previous = play
        if delta['away'] < 0 or delta['home'] < 0 or not any(delta.values()):
            continue
        scorer = 'away' if delta['away'] > delta['home'] else 'home'
        other = 'home' if scorer == 'away' else 'away'
        if scorer == side and not delta[other]:
            points += delta[scorer]
        else:
            side, points, against = scorer, delta[scorer], delta[other]
    return dict(side=side, points=points, against=against) if side else None


def game_center(context, away_team, home_team):
    """The JSON for a game's live page, built from ``espn_game``'s context. Plays are newest first."""
    payload, mapped = context['payload'], context['mapped']
    teams, side_of = _teams(payload, mapped, away_team, home_team)
    _players(payload, teams, side_of)
    espn_away = mapped['homeaway'].get(away_team) == 'away'
    plays = []
    for play in _plays(payload):
        ours = dict(away=play['away'] if espn_away else play['home'], home=play['home'] if espn_away else play['away'])
        plays.append(dict(id=play['id'], period=play['period'], clock=play['clock'], text=play['text'], type=play['type'],
                          side=side_of.get(play['team']), scoring=play['made'] and play['value'] > 0, value=play['value'],
                          **ours))
    run = _scoring_run(plays)
    return dict(
        status=_status(payload, context['live']), live=context['live'], espn_event_id=context['event_id'],
        espn_url=f"https://www.espn.com/mens-college-basketball/game/_/gameId/{context['event_id']}",
        teams=teams, plays=list(reversed(plays)),
        run=run if run and run['points'] >= 6 else None,
        has_box=any(team.get('players') for team in teams.values()))
