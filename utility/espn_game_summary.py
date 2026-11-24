"""Optional ESPN game-summary details for postgame assessments.

ESPN's ``site.api.espn.com`` summary endpoint is public but undocumented, so
every field is treated as optional. Fetching is bounded (short timeouts, size
cap, numeric event IDs only) and any failure yields ``None`` plus a reason; the
assessment never depends on it. Plays are reduced to a compact deterministic
digest with ESPN play IDs as references instead of sending raw play logs.
"""
import re

import requests

from utility.game_broadcasts import alias_index, names_match

SUMMARY_URL = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary'
MAX_BYTES = 6 * 1024 * 1024
SOURCE = 'ESPN game summary (unofficial public feed)'


def fetch_summary(event_id, get=requests.get, timeout=(3, 8)):
    """Return ``(payload, reason)``; payload is ``None`` when unavailable."""
    if not event_id or not re.fullmatch(r'\d{5,12}', str(event_id)):
        return None, 'no ESPN event ID is stored for this game'
    try:
        response = get(SUMMARY_URL, params={'event': str(event_id)}, timeout=timeout,
                       headers={'User-Agent': 'courtside-local/1.0', 'Accept': 'application/json'})
        if response.status_code != 200:
            return None, f'ESPN returned HTTP {response.status_code}'
        if len(response.content or b'') > MAX_BYTES:
            return None, 'ESPN response was unexpectedly large'
        payload = response.json()
    except (requests.RequestException, ValueError):
        return None, 'the ESPN summary feed could not be reached'
    if not isinstance(payload, dict):
        return None, 'the ESPN summary had an unexpected shape'
    return payload, None


def _int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def clock_seconds(display):
    """'12:34' -> 754, '45.2' -> 45.2; ``None`` when unparseable."""
    text = str(display or '').strip()
    match = re.fullmatch(r'(\d{1,2}):(\d{2})(?:\.\d+)?', text)
    if match:
        return int(match[1]) * 60 + int(match[2])
    try:
        return float(text)
    except ValueError:
        return None


def map_sides(payload, away_team, home_team, mappings=(), listing=None):
    """Map ESPN competitor IDs to the canonical away/home names.

    Uses ESPN team names (exact/alias matches only). When names cannot be
    matched, the stored ESPN listing for this event, which shares ESPN's own
    home/away designation, is used to orient the teams.
    """
    try:
        competitors = payload['header']['competitions'][0]['competitors']
    except (KeyError, IndexError, TypeError):
        return None
    if not isinstance(competitors, list) or len(competitors) != 2:
        return None
    aliases = alias_index(mappings)
    sides = {}
    for competitor in competitors:
        team = competitor.get('team') if isinstance(competitor, dict) else None
        if not isinstance(team, dict) or not team.get('id'):
            return None
        names = [team.get(key) for key in ('location', 'displayName', 'shortDisplayName', 'name') if team.get(key)]
        for canonical in (away_team, home_team):
            if any(names_match(name, canonical, aliases) for name in names):
                sides[str(team['id'])] = canonical
        if str(team['id']) not in sides and listing:
            espn_side = competitor.get('homeAway')
            listed = listing.get('away_team') if espn_side == 'away' else listing.get('home_team') if espn_side == 'home' else None
            for canonical in (away_team, home_team):
                if listed and names_match(listed, canonical, aliases):
                    sides[str(team['id'])] = canonical
    if sorted(sides.values()) != sorted((away_team, home_team)):
        return None
    scores = {sides[str(c['team']['id'])]: _int(c.get('score')) for c in competitors}
    homeaway = {sides[str(c['team']['id'])]: c.get('homeAway') for c in competitors}
    return dict(ids=sides, scores=scores, homeaway=homeaway)


def _plays(payload):
    plays = payload.get('plays')
    if not isinstance(plays, list):
        return []
    valid = []
    for index, play in enumerate(plays):
        if not isinstance(play, dict):
            continue
        period = _int((play.get('period') or {}).get('number')) if isinstance(play.get('period'), dict) else None
        away, home = _int(play.get('awayScore')), _int(play.get('homeScore'))
        if period is None or away is None or home is None:
            continue
        valid.append(dict(id=str(play.get('id') or f'index-{index}'), order=_int(play.get('sequenceNumber')) or index,
                          period=period, clock=str((play.get('clock') or {}).get('displayValue') or ''),
                          seconds=clock_seconds((play.get('clock') or {}).get('displayValue')),
                          away=away, home=home, team=str((play.get('team') or {}).get('id') or ''),
                          type=str((play.get('type') or {}).get('text') or ''), text=str(play.get('text') or '')[:140],
                          shooting=play.get('shootingPlay') is True, attempted=_int(play.get('pointsAttempted')),
                          made=play.get('scoringPlay') is True, value=_int(play.get('scoreValue')) or 0,
                          athlete=str((((play.get('participants') or [{}])[0] or {}).get('athlete') or {}).get('id') or '')
                          if isinstance(play.get('participants'), list) else ''))
    # Keep the feed's own order: ESPN sequence numbers are not monotonic (free
    # throws can carry lower numbers than the substitutions logged before them),
    # and sorting by them moved late first-half scores past the period's end.
    return valid


def _when(play):
    period = play['period']
    label = f'H{period}' if period <= 2 else f'OT{period - 2}'
    return f"{label} {play['clock']}".strip()


def summarize_plays(plays, sides, homeaway, away_team, home_team, run_threshold=8):
    """Deterministic digest: halftime, lead changes, ties, largest leads, runs,
    turnovers/fouls by ESPN play type, and late-game scoring with play IDs.

    ``homeaway`` maps canonical names to ESPN's 'home'/'away' so the running
    awayScore/homeScore columns are read from the correct team.
    """
    if len(plays) < 20:
        return None
    espn_away = next(team for team, side in homeaway.items() if side == 'away')
    espn_home = next(team for team, side in homeaway.items() if side == 'home')

    def score(play):
        return {espn_away: play['away'], espn_home: play['home']}

    facts = []
    previous = {away_team: 0, home_team: 0}
    leader, lead_changes, ties = None, 0, 0
    largest = {away_team: (0, None), home_team: (0, None)}
    runs, current = [], None
    turnovers = {away_team: 0, home_team: 0}
    fouls = {away_team: 0, home_team: 0}
    halftime = None
    final_period = max(play['period'] for play in plays)
    late = []
    late_start = None
    for play in plays:
        team = sides.get(play['team'])
        if team and 'turnover' in play['type'].lower():
            turnovers[team] += 1
        if team and 'foul' in play['type'].lower():
            fouls[team] += 1
        now = score(play)
        if play['period'] == 1:
            halftime = now
        in_late = (play['period'] == 2 and play['seconds'] is not None and play['seconds'] <= 300) or play['period'] > 2
        if in_late and late_start is None:
            late_start = dict(previous)
        delta = {name: now[name] - previous[name] for name in now}
        if any(value < 0 for value in delta.values()):
            previous = now  # A corrected score; do not infer a scoring event.
            continue
        scorers = [name for name, value in delta.items() if value > 0]
        if scorers:
            for name in scorers:
                if current and current['team'] == name:
                    current.update(points=current['points'] + delta[name], end=play)
                else:
                    if current and current['points'] >= run_threshold:
                        runs.append(current)
                    current = dict(team=name, points=delta[name], start=play, end=play)
            if len(scorers) == 2:
                current = None
            if in_late:
                late.append((play, scorers, delta))
            margin = now[away_team] - now[home_team]
            new_leader = away_team if margin > 0 else home_team if margin < 0 else None
            if new_leader is None and leader is not None:
                ties += 1
            if new_leader and leader and new_leader != leader:
                lead_changes += 1
            if new_leader:
                leader = new_leader
                if abs(margin) > largest[new_leader][0]:
                    largest[new_leader] = (abs(margin), play)
        previous = now
    if current and current['points'] >= run_threshold:
        runs.append(current)

    if halftime:
        facts.append(dict(id='pbp-halftime', label='Halftime score (ESPN play-by-play)',
                          value=f'{away_team} {halftime[away_team]}, {home_team} {halftime[home_team]}',
                          data=dict(scores=dict(halftime))))
    facts.append(dict(id='pbp-lead-changes', label='Lead changes and ties (ESPN play-by-play)',
                      value=f'{lead_changes} lead changes; {ties} times tied after the opening score',
                      data=dict(lead_changes=lead_changes, ties=ties)))
    for team in (away_team, home_team):
        size, play = largest[team]
        side = 'away' if team == away_team else 'home'
        facts.append(dict(id=f'pbp-largest-lead-{side}', label=f'{team} largest lead (ESPN play-by-play)', team=team,
                          value=f'{size} points' + (f" ({_when(play)}, ESPN play {play['id']})" if play else '; never led'),
                          data=dict(points=size, when=_when(play) if play else None, period=play['period'] if play else None,
                                    seconds=play['seconds'] if play else None)))
    for index, run in enumerate(sorted(runs, key=lambda r: (-r['points'], r['start']['order']))[:3], 1):
        facts.append(dict(id=f'pbp-run-{index}', label=f"{run['team']} scoring run (ESPN play-by-play)", team=run['team'],
                          value=f"{run['points']}-0 run from {_when(run['start'])} to {_when(run['end'])} "
                                f"(ESPN plays {run['start']['id']}–{run['end']['id']})",
                          data=dict(points=run['points'], start=_when(run['start']), end=_when(run['end']),
                                    period=run['start']['period'], start_seconds=run['start']['seconds'],
                                    score_before=score(run['start']), score_after=score(run['end']))))
    facts.append(dict(id='pbp-turnovers-fouls', label='Turnovers and fouls by ESPN play type',
                      value=f'{away_team}: {turnovers[away_team]} turnovers, {fouls[away_team]} fouls; '
                            f'{home_team}: {turnovers[home_team]} turnovers, {fouls[home_team]} fouls '
                            '(play-type counts; may differ from the official box score)',
                      data=dict(turnovers=dict(turnovers), fouls=dict(fouls))))
    if late_start is not None:
        last = score(plays[-1])
        window = 'the final five minutes of regulation' + (' and overtime' if final_period > 2 else '')
        facts.append(dict(id='pbp-late-game', label='Late-game scoring (ESPN play-by-play)',
                          value=f'Score entering {window}: {away_team} {late_start[away_team]}, {home_team} {late_start[home_team]}; '
                                f'points in that window: {away_team} {last[away_team] - late_start[away_team]}, '
                                f'{home_team} {last[home_team] - late_start[home_team]}',
                          data=dict(entering=dict(late_start), points={t: last[t] - late_start[t] for t in last},
                                    overtime=final_period > 2)))
        for index, (play, scorers, delta) in enumerate(late[-4:], 1):
            facts.append(dict(id=f'pbp-late-{index}', label='Late scoring play (ESPN play-by-play)', team=scorers[0],
                              value=f"{_when(play)}: {play['text'] or ', '.join(scorers) + ' scored'} "
                                    f"(score {away_team} {score(play)[away_team]}, {home_team} {score(play)[home_team]}; ESPN play {play['id']})",
                              data=dict(when=_when(play), seconds=play['seconds'], period=play['period'],
                                        points=delta[scorers[0]], score=score(play))))
    if final_period > 2:
        facts.append(dict(id='pbp-overtime', label='Overtime periods', value=str(final_period - 2),
                          data=dict(periods=final_period - 2)))
    return facts


def _segment_label(period):
    return {1: 'First half', 2: 'Second half'}.get(period, 'Overtime')


def half_breakdown(plays, sides, homeaway, away_team, home_team, names=None, run_threshold=7):
    """Per-half box score from ESPN plays: score, shooting splits, turnovers,
    fouls, rebounds, lead changes, largest leads, runs and top scorers.

    Every number appears in the fact text so it can be quoted and cited.
    """
    names = names or {}
    espn_away = next(team for team, side in homeaway.items() if side == 'away')
    espn_home = next(team for team, side in homeaway.items() if side == 'home')
    teams = (away_team, home_team)
    segments = {}
    previous = {away_team: 0, home_team: 0}
    for play in plays:
        key = min(play['period'], 3)  # Overtime periods are grouped.
        seg = segments.setdefault(key, dict(
            start=dict(previous), shots={t: dict(fg=[0, 0], three=[0, 0], ft=[0, 0]) for t in teams},
            turnovers={t: 0 for t in teams}, fouls={t: 0 for t in teams}, oreb={t: 0 for t in teams},
            dreb={t: 0 for t in teams}, scorers={}, leader=None, lead_changes=0, largest={t: (0, None) for t in teams},
            runs=[], current=None, end=None))
        team = sides.get(play['team'])
        kind = play['type'].lower()
        if team:
            if play['shooting'] and play['attempted'] in (1, 2, 3):
                bucket = 'ft' if play['attempted'] == 1 else 'fg'
                seg['shots'][team][bucket][1] += 1
                seg['shots'][team][bucket][0] += int(play['made'])
                if play['attempted'] == 3:
                    seg['shots'][team]['three'][1] += 1
                    seg['shots'][team]['three'][0] += int(play['made'])
                if play['made'] and play['athlete']:
                    scorer = seg['scorers'].setdefault((team, play['athlete']), 0)
                    seg['scorers'][(team, play['athlete'])] = scorer + (play['value'] or play['attempted'])
            if 'turnover' in kind:
                seg['turnovers'][team] += 1
            if 'foul' in kind:
                seg['fouls'][team] += 1
            if 'offensive rebound' in kind:
                seg['oreb'][team] += 1
            if 'defensive rebound' in kind:
                seg['dreb'][team] += 1
        now = {espn_away: play['away'], espn_home: play['home']}
        delta = {t: now[t] - previous[t] for t in teams}
        if all(value >= 0 for value in delta.values()):
            for t in [t for t in teams if delta[t] > 0]:
                current = seg['current']
                if current and current['team'] == t:
                    current.update(points=current['points'] + delta[t], end=play)
                else:
                    if current and current['points'] >= run_threshold:
                        seg['runs'].append(current)
                    seg['current'] = dict(team=t, points=delta[t], start=play, end=play)
            if any(delta.values()):
                margin = now[away_team] - now[home_team]
                leader = away_team if margin > 0 else home_team if margin < 0 else None
                if leader and seg['leader'] and leader != seg['leader']:
                    seg['lead_changes'] += 1
                if leader:
                    seg['leader'] = leader
                    if abs(margin) > seg['largest'][leader][0]:
                        seg['largest'][leader] = (abs(margin), play)
        seg['end'] = dict(now)
        previous = now
    facts = []
    for key in sorted(segments):
        seg = segments[key]
        if seg['current'] and seg['current']['points'] >= run_threshold:
            seg['runs'].append(seg['current'])
        label = _segment_label(key)
        points = {t: seg['end'][t] - seg['start'][t] for t in teams}
        shots = {}
        for t in teams:
            shots[t] = {name: dict(made=made, attempts=attempts, pct=round(100 * made / attempts, 1) if attempts else None)
                        for name, (made, attempts) in seg['shots'][t].items()}
        scorers = sorted(((pts, names.get(athlete) or '', t) for (t, athlete), pts in seg['scorers'].items() if names.get(athlete)),
                         key=lambda item: (-item[0], item[1]))[:4]
        runs = sorted(seg['runs'], key=lambda r: (-r['points'], r['start']['order']))[:3]

        def split(t, name):
            value = shots[t][name]
            return f"{value['made']}-{value['attempts']}" + (f" ({value['pct']}%)" if value['attempts'] else '')
        text = [f"{label} scoring: {away_team} {points[away_team]}, {home_team} {points[home_team]}; "
                f"score after the {label.lower()}: {away_team} {seg['end'][away_team]}, {home_team} {seg['end'][home_team]}"]
        for t in teams:
            text.append(f"{t}: FG {split(t, 'fg')}, 3PT {split(t, 'three')}, FT {split(t, 'ft')}, "
                        f"{seg['turnovers'][t]} turnovers, {seg['fouls'][t]} fouls, {seg['oreb'][t]} offensive rebounds, "
                        f"{seg['oreb'][t] + seg['dreb'][t]} rebounds")
        text.append(f"{seg['lead_changes']} lead changes")
        for t in teams:
            size, play = seg['largest'][t]
            if size:
                text.append(f"{t} largest lead {size} ({_when(play)})")
        for run in runs:
            text.append(f"{run['team']} {run['points']}-0 run, {_when(run['start'])} to {_when(run['end'])}")
        if scorers:
            text.append('top scorers: ' + ', '.join(f'{name} ({t}) {pts}' for pts, name, t in scorers))
        facts.append(dict(
            id=f"pbp-segment-{key}", label=f'{label} breakdown (ESPN play-by-play)', value='; '.join(text),
            data=dict(segment=key, label=label, points=points, start=seg['start'], end=seg['end'], shots=shots,
                      turnovers=seg['turnovers'], fouls=seg['fouls'], offensive_rebounds=seg['oreb'],
                      rebounds={t: seg['oreb'][t] + seg['dreb'][t] for t in teams}, lead_changes=seg['lead_changes'],
                      largest={t: dict(points=seg['largest'][t][0], when=_when(seg['largest'][t][1]) if seg['largest'][t][1] else None)
                               for t in teams},
                      runs=[dict(team=r['team'], points=r['points'], start=_when(r['start']), end=_when(r['end'])) for r in runs],
                      scorers=[dict(player=name, team=t, points=pts) for pts, name, t in scorers])))
    return facts


def athlete_names(payload):
    names = {}
    try:
        for group in payload['boxscore']['players']:
            for athlete in group['statistics'][0]['athletes']:
                person = athlete.get('athlete') or {}
                if person.get('id') and person.get('displayName'):
                    names[str(person['id'])] = person['displayName']
    except (KeyError, IndexError, TypeError):
        pass
    return names


ESPN_STAT_KEYS = ('minutes', 'points', 'fieldGoalsMade-fieldGoalsAttempted',
                  'threePointFieldGoalsMade-threePointFieldGoalsAttempted', 'freeThrowsMade-freeThrowsAttempted',
                  'rebounds', 'assists', 'turnovers')


def espn_player_lines(payload, sides, limit=5):
    """Top scorers per team from the ESPN box score, when its layout is known."""
    try:
        groups = payload['boxscore']['players']
    except (KeyError, TypeError):
        return {}
    lines = {}
    for group in groups if isinstance(groups, list) else []:
        try:
            team = sides.get(str(group['team']['id']))
            stats = group['statistics'][0]
            keys, athletes = stats['keys'], stats['athletes']
        except (KeyError, IndexError, TypeError):
            continue
        if not team or not isinstance(keys, list) or not all(key in keys for key in ESPN_STAT_KEYS):
            continue
        rows = []
        for athlete in athletes if isinstance(athletes, list) else []:
            values = athlete.get('stats') if isinstance(athlete, dict) else None
            name = ((athlete.get('athlete') or {}).get('displayName') if isinstance(athlete, dict) else None)
            if not name or not isinstance(values, list) or len(values) != len(keys):
                continue
            row = dict(zip(keys, values))
            points = _int(row['points'])
            if points is None:
                continue
            rows.append((points, name, row))
        rows.sort(key=lambda item: (-item[0], item[1]))
        lines[team] = [dict(player=name, points=points, line=(
            f"{points} pts, {row['fieldGoalsMade-fieldGoalsAttempted']} FG, "
            f"{row['threePointFieldGoalsMade-threePointFieldGoalsAttempted']} 3PT, "
            f"{row['freeThrowsMade-freeThrowsAttempted']} FT, {row['rebounds']} reb, {row['assists']} ast, "
            f"{row['turnovers']} tov in {row['minutes']} min"), stats=_player_stats(row)) for points, name, row in rows[:limit]]
    return lines


def _player_stats(row):
    def pair(key):
        value = _made_attempted(row.get(key))
        return list(value) if value else None
    return dict(points=_int(row.get('points')), minutes=_int(row.get('minutes')), fg=pair('fieldGoalsMade-fieldGoalsAttempted'),
                three=pair('threePointFieldGoalsMade-threePointFieldGoalsAttempted'), ft=pair('freeThrowsMade-freeThrowsAttempted'),
                rebounds=_int(row.get('rebounds')), assists=_int(row.get('assists')), turnovers=_int(row.get('turnovers')))


def _made_attempted(text):
    match = re.fullmatch(r'\s*(\d+)-(\d+)\s*', str(text or ''))
    return (int(match[1]), int(match[2])) if match else None


def espn_team_totals(payload, sides, away_team, home_team):
    """Team box totals from ESPN, with percentages computed here (not by ESPN or the model)."""
    try:
        groups = payload['boxscore']['teams']
    except (KeyError, TypeError):
        return []
    facts = []
    for group in groups if isinstance(groups, list) else []:
        try:
            team = sides.get(str(group['team']['id']))
            stats = {item['name']: item.get('displayValue') for item in group['statistics'] if isinstance(item, dict)}
        except (KeyError, TypeError):
            continue
        shooting = [(label, _made_attempted(stats.get(key))) for label, key in (
            ('FG', 'fieldGoalsMade-fieldGoalsAttempted'), ('3PT', 'threePointFieldGoalsMade-threePointFieldGoalsAttempted'),
            ('FT', 'freeThrowsMade-freeThrowsAttempted'))]
        if not team or any(value is None for _, value in shooting):
            continue
        parts = [f'{label} {made}-{attempts}' + (f' ({100 * made / attempts:.1f}%)' if attempts else '')
                 for label, (made, attempts) in shooting]
        for label, key in (('rebounds', 'totalRebounds'), ('offensive rebounds', 'offensiveRebounds'),
                           ('assists', 'assists'), ('turnovers', 'totalTurnovers'), ('fouls', 'fouls'),
                           ('points in the paint', 'pointsInPaint'), ('points off turnovers', 'turnoverPoints'),
                           ('fast-break points', 'fastBreakPoints')):
            if _int(stats.get(key)) is not None:
                parts.append(f'{_int(stats[key])} {label}')
        side = 'away' if team == away_team else 'home'
        data = {label: dict(made=made, attempts=attempts, pct=round(100 * made / attempts, 1) if attempts else None)
                for label, (made, attempts) in shooting}
        data.update({key: _int(stats.get(key)) for key in ('totalRebounds', 'offensiveRebounds', 'assists',
                     'totalTurnovers', 'fouls', 'pointsInPaint', 'turnoverPoints', 'fastBreakPoints')})
        facts.append(dict(id=f'espn-team-{side}', label=f'{team} game team totals (ESPN box score)', team=team,
                          value='; '.join(parts) + '. Single-game totals only; no season comparison', data=data))
    return facts if len(facts) == 2 else []


def game_details(event_id, away_team, home_team, away_points, home_points, mappings=(), listing=None,
                 fetch=fetch_summary):
    """Fetch and digest one game; always returns a dict with ``availability``."""
    payload, reason = fetch(event_id)
    if payload is None:
        return dict(availability='unavailable', reason=reason, event_id=event_id, facts=[], players={})
    mapped = map_sides(payload, away_team, home_team, mappings, listing)
    if not mapped:
        return dict(availability='unavailable', reason='ESPN teams could not be matched to this game',
                    event_id=event_id, facts=[], players={})
    if mapped['scores'] != {away_team: int(away_points), home_team: int(home_points)}:
        return dict(availability='unavailable', reason='the ESPN final score does not match the stored final',
                    event_id=event_id, facts=[], players={})
    plays = _plays(payload)
    facts = summarize_plays(plays, mapped['ids'], mapped['homeaway'], away_team, home_team) or []
    reason = None if facts else 'ESPN play-by-play was empty or too short'
    if facts:
        ending = {team: plays[-1]['away'] if mapped['homeaway'][team] == 'away' else plays[-1]['home']
                  for team in (away_team, home_team)}
        if ending != mapped['scores']:
            facts, reason = [], 'the ESPN play log does not end at the final score'
    if facts:
        facts += half_breakdown(plays, mapped['ids'], mapped['homeaway'], away_team, home_team, athlete_names(payload))
    players = espn_player_lines(payload, mapped['ids'])
    facts = espn_team_totals(payload, mapped['ids'], away_team, home_team) + facts
    for fact in facts:
        fact['source'] = SOURCE + f', event {event_id}'
    has_plays = any(fact['id'].startswith('pbp-') for fact in facts)
    return dict(availability='available' if has_plays else 'partial' if facts or players else 'unavailable',
                reason=reason, event_id=event_id, facts=facts, players=players)
