"""Compact per-game play-by-play aggregates for the season store (build plan, Stage 2).

``game_aggregates(payload, inputs)`` runs the Stage 1 parser, possessions and
lineup tracker on one game and returns only what season metrics need, a few KB
per game: player on/off totals, shooting by zone, 2-man pairs and the ESPN
pickcenter lines. Summing these rows over a season reproduces the per-game
Stage 1 numbers exactly, because they come from the same stints.

The same data-quality rules apply: no play-by-play rows unless the parsed
points equal the final score, and no on/off or pair rows for a team whose
lineups failed the integrity check.
"""
from utility.analytics.common import LATE_SECONDS, REGULATION
from utility.analytics.lineups import on_off, rollup
from utility.analytics.store import ANALYTICS_VERSION, _game, _prepare


def _int(value):
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def _float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def pickcenter_lines(payload):
    """ESPN pickcenter entries as ``game_lines`` rows. ESPN's ``spread`` is the
    home team's line (negative when the home team is favored)."""
    rows, seen = [], set()
    for entry in (payload or {}).get('pickcenter') or []:
        if not isinstance(entry, dict):
            continue
        provider = str(((entry.get('provider') or {}).get('name')) or '').strip()
        if not provider or provider in seen:
            continue
        seen.add(provider)
        row = dict(provider=provider[:80], spread=_float(entry.get('spread')), total=_float(entry.get('overUnder')),
                   home_moneyline=_int((entry.get('homeTeamOdds') or {}).get('moneyLine')),
                   away_moneyline=_int((entry.get('awayTeamOdds') or {}).get('moneyLine')),
                   details=str(entry.get('details') or '')[:80] or None)
        if any(row[key] is not None for key in ('spread', 'total', 'home_moneyline', 'away_moneyline')):
            rows.append(row)
    return rows


def game_aggregates(payload, inputs):
    """Return ``dict(game, players, zones, pairs, lines)``.

    ``game`` always exists and says why play-by-play rows are absent
    (``status`` is ``ok``, ``no_pbp`` or ``score_mismatch``). Players are keyed
    by their box-score spelling plus ESPN athlete id.
    """
    G = _game(payload, inputs)
    _prepare(G, payload, inputs)
    status = 'score_mismatch' if 'pbp_score_mismatch' in G.flags else 'ok' if G.has_pbp else 'no_pbp'
    possessions = {name: sum(1 for p in G.possessions if p['offense'] == name) for name in G.teams}
    game = dict(analytics_version=ANALYTICS_VERSION, status=status, flags=sorted(set(G.flags)),
                away_lineups_ok=bool(G.lineups_ok.get(G.away)) if status == 'ok' else False,
                home_lineups_ok=bool(G.lineups_ok.get(G.home)) if status == 'ok' else False,
                possessions_ok=bool(G.poss_ok) if status == 'ok' else False,
                away_possessions=possessions[G.away] if status == 'ok' else None,
                home_possessions=possessions[G.home] if status == 'ok' else None,
                game_seconds=G.game_seconds if status == 'ok' else None)
    result = dict(game=game, players=[], zones=[], pairs=[], lines=pickcenter_lines(payload))
    if status != 'ok':
        return result
    people = G.parsed['players']

    def name(pid):  # A lineup can hold an athlete ESPN left out of its box roster.
        return (people.get(pid) or {}).get('name') or str(pid)
    late_start = REGULATION - LATE_SECONDS
    points, clutch, zones = {}, {}, {}
    for event in G.events:
        pid = event.get('player')
        if event['kind'] in ('shot', 'ft') and pid and event.get('points'):
            points[pid] = points.get(pid, 0) + event['points']
            if event['elapsed'] > late_start:
                clutch[pid] = clutch.get(pid, 0) + event['points']
        if event['kind'] == 'shot' and pid:
            row = zones.setdefault((pid, event.get('zone') or 'two_unknown'), [0, 0, 0])
            row[0] += 1
            if event.get('made'):
                row[1] += 1
                if event.get('assist'):
                    row[2] += 1
    rebounds = [e for e in G.events if e['kind'] == 'rebound' and e.get('offensive') is not None]
    for team in G.teams:
        ok = G.lineups_ok.get(team)
        onoff = on_off(G.stints, team, G.opp(team))[0] if ok else {}
        members = {pid for pid, person in people.items() if person.get('team') == team
                   and (pid in onoff or pid in points or person.get('played'))}
        for pid in sorted(members, key=name):
            row = dict(team=team, player=name(pid), espn_player_id=str(pid), lineups_ok=bool(ok),
                       points=points.get(pid, 0), clutch_points=clutch.get(pid, 0))
            split = onoff.get(pid)
            if split:
                on, off = split['on'], split['off']
                available = [e for e in rebounds if e.get('stint') is not None and pid in G.stints[e['stint']]['lineup'][team]]
                row.update(seconds_on=on['seconds'], points_for_on=on['points_for'], points_against_on=on['points_against'],
                           off_poss_on=on['off_poss'], def_poss_on=on['def_poss'], seconds_off=off['seconds'],
                           points_for_off=off['points_for'], points_against_off=off['points_against'],
                           off_poss_off=off['off_poss'], def_poss_off=off['def_poss'], rebound_chances=len(available),
                           rebounds=sum(1 for e in available if e.get('player') == pid))
            elif ok:
                row.update(seconds_on=0)  # Listed but never on the floor in a reliable stint.
            result['players'].append(row)
        for (pid, zone), (attempts, makes, assisted) in sorted(zones.items(), key=lambda item: (name(item[0][0]), item[0][1])):
            if G.player_team(pid) == team or (pid not in people and pid in onoff):
                result['zones'].append(dict(team=team, player=name(pid), espn_player_id=str(pid), zone=zone,
                                            attempts=attempts, makes=makes, assisted_makes=assisted))
        if ok:
            for (a, b), row in sorted(rollup(G.stints, team, G.opp(team), 2).items(),
                                      key=lambda item: (name(item[0][0]), name(item[0][1]))):
                first, second = sorted((a, b), key=lambda pid: (name(pid), str(pid)))
                result['pairs'].append(dict(team=team, player_a=name(first), player_b=name(second),
                                            espn_player_a=str(first), espn_player_b=str(second), seconds=row['seconds'],
                                            points_for=row['points_for'], points_against=row['points_against'],
                                            off_poss=row['off_poss'], def_poss=row['def_poss']))
    return result
