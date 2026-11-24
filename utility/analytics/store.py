"""Run the engine for one game and assemble the versioned analytics store.

``build_store(payload, inputs)`` is pure: ``payload`` is the ESPN summary
(or ``None``), ``inputs`` the JSON from ``inputs.load_inputs``. It never
raises for bad data; it records flags and gaps instead.

Data-quality rules (build plan, Stage 1):
* play-by-play points must equal the final score, or no play-by-play metric is built;
* a team whose stints ever show other than five players loses its lineup metrics;
* play-by-play possessions must land within 4% of the box-score estimate, or
  possession-based rates use the estimate and the store says so;
* metrics below their minimum sample are stored, marked, and never offered to Claude.
"""
import logging
import time

from utility.analytics import creative, lineups, players, season, team  # noqa: F401  (register metrics)
from utility.analytics.catalog import BY_KEY, GROUPS, SECTIONS, SOURCE_LABELS
from utility.analytics.common import COMPUTE, Collector, Game, num, source_text
from utility.analytics.pbp import parse
from utility.analytics.possessions import box_estimate, split

LOGGER = logging.getLogger(__name__)
ANALYTICS_VERSION = 'analytics-v1'
POSSESSION_TOLERANCE = 0.04
EVIDENCE_FLOOR = 0.45
EVIDENCE_TOKEN_BUDGET = 12000
FLAG_TEXT = {
    'pbp_unavailable': 'No usable ESPN play-by-play, so play-by-play metrics are absent',
    'pbp_score_mismatch': 'ESPN play-by-play points do not match the final score, so play-by-play metrics are absent',
    'possessions_box_estimate': 'Play-by-play possessions were more than 4% from the box-score estimate; rates use the estimate',
    'shot_coordinates_unverified': 'ESPN shot coordinates disagreed with shot distances, so three-point locations are unverified',
    'early_season': 'At least one team has fewer than three earlier games, so season comparisons are thin',
    'no_kenpom': 'No KenPom snapshot before this game for at least one team',
    'no_forecast': 'No pregame forecast is available',
    'box_from_espn': 'No canonical box score yet; box-score metrics use the ESPN box score',
    'lineups_ok': 'Lineups passed every integrity check',
}


# ------------------------------------------------------------------ inputs → Game

def _team_box_from_espn(payload, sides):
    """Matchups-style totals from ESPN's team box (fallback only)."""
    def pair(text):
        try:
            made, attempts = str(text).split('-')
            return int(made), int(attempts)
        except (ValueError, AttributeError):
            return None, None
    totals = {}
    for group in ((payload or {}).get('boxscore') or {}).get('teams') or []:
        team = sides.get(str(((group or {}).get('team') or {}).get('id')))
        stats = {item.get('name'): item.get('displayValue') for item in group.get('statistics') or [] if isinstance(item, dict)}
        if not team:
            continue
        fgm, fga = pair(stats.get('fieldGoalsMade-fieldGoalsAttempted'))
        fg3m, fg3a = pair(stats.get('threePointFieldGoalsMade-threePointFieldGoalsAttempted'))
        ftm, fta = pair(stats.get('freeThrowsMade-freeThrowsAttempted'))
        row = dict(team_fgm=fgm, team_fga=fga, team_fg3m=fg3m, team_fg3a=fg3a, team_ftm=ftm, team_fta=fta,
                   team_orb=num(stats.get('offensiveRebounds')), team_drb=num(stats.get('defensiveRebounds')),
                   team_trb=num(stats.get('totalRebounds')), team_ast=num(stats.get('assists')),
                   team_stl=num(stats.get('steals')), team_blk=num(stats.get('blocks')),
                   team_tov=num(stats.get('totalTurnovers')), team_pf=num(stats.get('fouls')))
        row['team_poss'] = box_estimate(fga, row['team_orb'], row['team_tov'], fta)
        totals[team] = row
    if len(totals) != 2:
        return {}
    a, b = list(totals)
    for mine, theirs in ((a, b), (b, a)):
        for key, value in list(totals[theirs].items()):
            if key.startswith('team_'):
                totals[mine]['opponent_' + key[5:]] = value
    return totals


def _player_rows_from_espn(parsed):
    rows = {}
    for player in (parsed or {}).get('players', {}).values():
        if player.get('played'):
            rows.setdefault(player['team'], []).append(dict(player=player['name'], mp=player.get('minutes'),
                                                            role='Starter' if player['starter'] else 'Reserve'))
    return rows


def _game(payload, inputs):
    meta = inputs['game']
    away, home, day = meta['away_team'], meta['home_team'], str(meta['date'])[:10]
    gameid = str(meta['gameid'])
    G = Game(gameid=gameid, date=day, season=meta.get('season'), away=away, home=home,
             final={away: int(meta['away_points']), home: int(meta['home_points'])}, neutral=meta.get('neutral_site'),
             kenpom=inputs.get('kenpom') or {}, styles=inputs.get('styles') or {}, prediction=inputs.get('prediction'),
             payload=payload)
    for name in G.teams:
        rows = (inputs.get('team_games') or {}).get(name) or []
        # No hidden lookahead: only games strictly before the assessed date.
        G.history[name] = sorted((r for r in rows if str(r.get('date'))[:10] < day and str(r.get('gameid')) != gameid),
                                 key=lambda r: str(r.get('date')))
        this = [r for r in rows if str(r.get('gameid')) == gameid]
        if this:
            G.team_box[name] = this[0]
        players_rows = (inputs.get('player_games') or {}).get(name) or []
        G.box[name] = [r for r in players_rows if str(r.get('gameid')) == gameid]
        history = {}
        for row in players_rows:
            if str(row.get('date'))[:10] < day and str(row.get('gameid')) != gameid:
                history.setdefault(row['player'], []).append(row)
        G.player_history[name] = history
    return G


def _prepare(G, payload, inputs):
    sides = {str(k): v for k, v in (inputs.get('espn_sides') or {}).items()}
    if payload and sides and set(sides.values()) == set(G.teams):
        box_names = {name: [r['player'] for r in G.box.get(name, [])] for name in G.teams}
        try:
            G.parsed = parse(payload, sides, box_names)
        except Exception:  # Undocumented feed: never fail the store.
            LOGGER.exception('ESPN play-by-play could not be parsed for %s', G.gameid)
            G.parsed = None
    if len(G.team_box) != 2:
        G.team_box = _team_box_from_espn(payload, sides)
        for name, row in G.team_box.items():
            row.update(team_pts=G.final[name], opponent_pts=G.final[G.opp(name)])
        if G.team_box:
            G.flags.append('box_from_espn')
            G.box_source = 'ESPN box score'
    else:
        G.box_source = 'canonical box score'
    if not any(G.box.values()) and G.parsed:
        G.box = _player_rows_from_espn(G.parsed)
    if not G.parsed or not G.parsed.get('events'):
        G.flags.append('pbp_unavailable')
        G.parsed = None
        return
    G.flags.extend(G.parsed.get('flags') or [])
    if G.parsed['final'] != G.final:
        G.flags.append('pbp_score_mismatch')
        G.parsed = None
        return
    G.events = G.parsed['events']
    result = split(G.events, G.teams)
    G.possessions, G.unattached = result['possessions'], result['unattached_points']
    # The estimate formula assumes ORB and TO include team rebounds and team
    # turnovers; ESPN's team totals do, Sports Reference's ORB does not.
    espn_totals = _team_box_from_espn(payload, sides)
    G.possession_estimate = {name: box_possessions(espn_totals.get(name) or G.team_box.get(name)) for name in G.teams}
    G.estimate_source = 'ESPN team totals' if len(espn_totals) == 2 else G.box_source
    G.poss_ok = True
    for name in G.teams:
        estimate = G.possession_estimate[name]
        counted = sum(1 for p in G.possessions if p['offense'] == name)
        if estimate and abs(counted - estimate) / estimate > POSSESSION_TOLERANCE:
            G.poss_ok = False
    if not G.poss_ok:
        G.flags.append('possessions_box_estimate')
    tracked = lineups.track(G.parsed, G.possessions)
    G.stints = tracked['stints']
    G.lineup_problems = tracked['problems']
    G.lineups_ok = {name: name not in tracked['unreliable'] for name in G.teams}
    # Points-for in stints must sum to the final score.
    for name in G.teams:
        if sum(s['points'][name] for s in G.stints) != G.final[name]:
            G.lineups_ok[name] = False
    for name in G.teams:
        if not G.lineups_ok[name]:
            G.flags.append(f'lineups_unreliable:{name}')
    if all(G.lineups_ok.values()):
        G.flags.append('lineups_ok')


def box_possessions(row):
    """FGA - ORB + TO + 0.475 x FTA from this game's box totals."""
    row = row or {}
    return box_estimate(*(num(row.get(f'team_{k}')) for k in ('fga', 'orb', 'tov', 'fta')))


def _needs_met(G, need):
    if need == 'pbp':
        return G.has_pbp, 'no usable play-by-play for this game'
    if need == 'lineups':
        return G.has_pbp and any(G.lineups_ok.values()), 'lineups failed the integrity check'
    if need == 'history':
        return any(G.history.values()), 'neither team has an earlier game this season'
    if need == 'box':
        return len(G.team_box) == 2, 'no box score for this game'
    if need == 'kenpom':
        return all(G.kenpom.get(name) for name in G.teams), 'no KenPom snapshot before this game'
    if need == 'prediction':
        return (G.prediction or {}).get('provenance') in ('verified_archive', 'reconstructed'), 'no pregame forecast'
    if need == 'espn':
        return bool(G.payload), 'no ESPN summary for this game'
    return True, None


# ------------------------------------------------------------------ store

def build_store(payload, inputs):
    started = time.perf_counter()
    G = _game(payload, inputs)
    _prepare(G, payload, inputs)
    for name in G.teams:
        if len(G.history.get(name, [])) < 3:
            G.flags.append('early_season')
            break
    if not all(G.kenpom.get(name) for name in G.teams):
        G.flags.append('no_kenpom')
    provenance = (G.prediction or {}).get('provenance')
    if provenance not in ('verified_archive', 'reconstructed'):
        G.flags.append('no_forecast')
    M = Collector()
    reasons = {}
    for keys, needs, function in COMPUTE:
        unmet = [reason for ok, reason in (_needs_met(G, need) for need in needs) if not ok]
        if unmet:
            for key in keys:
                reasons[key] = unmet[0]
            continue
        before = len(M.metrics)
        try:
            function(G, M)
        except Exception:
            LOGGER.exception('Analytics group %s failed for %s', keys, G.gameid)
            del M.metrics[before:]
            for key in keys:
                reasons[key] = 'the computation failed for this game'
            continue
        if 'lineups' in needs:
            dropped = [m for m in M.metrics[before:] if m.get('team') and not G.lineups_ok.get(m['team'])]
            M.metrics = [m for m in M.metrics if m not in dropped]
    _quality(G, M)
    produced = {m['group'] for m in M.metrics}
    gaps = []
    for group in GROUPS:
        if group.key in produced:
            continue
        reason = ('needs season play-by-play (Stage 2)' if group.stage == 2 else reasons.get(group.key)
                  or ('no earlier games this season to compare against'
                      if 'S' in group.sources and min(len(G.history.get(n, [])) for n in G.teams) == 0
                      else 'nothing to report for this game'))
        gaps.append(dict(group=group.key, section=group.section, label=group.label, reason=reason))
    store = dict(
        analytics_version=ANALYTICS_VERSION, gameid=G.gameid, date=G.date, teams=dict(away=G.away, home=G.home),
        final=G.final, flags=sorted(set(G.flags)),
        sections=[dict(key=key, label=label) for key, label in SECTIONS],
        metrics=M.metrics, gaps=gaps, tables=_tables(G),
        meta=dict(possessions={name: sum(1 for p in G.possessions if p['offense'] == name) for name in G.teams}
                  if G.possessions else None,
                  possession_estimate={name: _round(value) for name, value in (G.possession_estimate or {}).items()} or None,
                  possession_estimate_source=G.estimate_source,
                  lineup_problems=G.lineup_problems or None,
                  coordinates=(G.parsed or {}).get('coordinates'), box_source=G.box_source,
                  season_games={name: len(G.history.get(name, [])) for name in G.teams},
                  sources=SOURCE_LABELS),
    )
    store['meta']['build_ms'] = round(1000 * (time.perf_counter() - started), 1)
    return store


def _quality(G, M):
    flags = sorted(set(G.flags))
    text = '; '.join(FLAG_TEXT.get(flag.split(':')[0], flag) + (f' ({flag.split(":", 1)[1]})' if ':' in flag else '')
                     for flag in flags) or 'No data-quality issues'
    M.add('quality.flags', ['data-quality'], 'Data quality', text, dict(flags=flags), salience=1)


def _tables(G):
    """Structured tables for the Analytics tab (everything, not just the
    metrics that reach Claude)."""
    teams = {}
    for name in G.teams:
        box = G.team_box.get(name) or {}
        ff = team.factors(box) if box else {}
        teams[name] = dict(points=G.final[name], possessions=G.possession_count(name),
                           efg=_round(ff.get('efg')), tov=_round(ff.get('tov')), orb=_round(ff.get('orb')),
                           ftr=_round(ff.get('ftr')), fgm=box.get('team_fgm'), fga=box.get('team_fga'),
                           fg3m=box.get('team_fg3m'), fg3a=box.get('team_fg3a'), ftm=box.get('team_ftm'),
                           fta=box.get('team_fta'), orb_count=box.get('team_orb'), drb=box.get('team_drb'),
                           ast=box.get('team_ast'), tov_count=box.get('team_tov'), stl=box.get('team_stl'),
                           blk=box.get('team_blk'))
    rows = {}
    for name in G.teams:
        rows[name] = []
        for row in G.box.get(name, []):
            if not (num(row.get('mp')) or 0):
                continue
            history = players.season_rows(G, name, row['player'])
            rows[name].append(dict(
                player=row['player'], starter=str(row.get('role') or '').lower() == 'starter', minutes=num(row.get('mp')),
                points=num(row.get('pts')), rebounds=num(row.get('trb')), assists=num(row.get('ast')),
                turnovers=num(row.get('tov')), efg=_round(players.efg(row)), ts=_round(players.ts(row)),
                usage=num(row.get('usg_pct')), ortg=num(row.get('ortg')), drtg=num(row.get('drtg')), bpm=num(row.get('bpm')),
                game_score=num(row.get('gmsc')), season_games=len(history),
                season_points=_round(players.mean([num(r.get('pts')) for r in history])),
                season_minutes=_round(players.mean([num(r.get('mp')) for r in history])),
                season_game_score=_round(players.mean([num(r.get('gmsc')) for r in history]))))
        rows[name].sort(key=lambda r: (-(r['minutes'] or 0)))
    timeline = []
    if G.has_pbp:
        found, _ = team.runs_of(G)
        timeline = [dict(kind='run', team=run['team'], points=run['points'], start=run['first_elapsed'],
                         end=run['end_elapsed'], label=f'{run["points"]}-0 {run["team"]}') for run in found]
        for name in G.teams:
            marks = [0] + [e['elapsed'] for e in G.events if e['team'] == name and e['kind'] == 'shot' and e['made']] + \
                [G.game_seconds]
            length, start, end = max((b - a, a, b) for a, b in zip(marks, marks[1:]))
            timeline.append(dict(kind='drought', team=name, seconds=length, start=start, end=end,
                                 label=f'{name} no field goal for {length // 60}:{length % 60:02d}'))
        margin = [dict(elapsed=row['elapsed'], margin=row['score'][G.away] - row['score'][G.home]) for row in G.scoring()]
    else:
        margin = []
    return dict(teams=teams, players=rows, lineups=lineups.tables(G) if G.has_pbp else {},
                timeline=dict(events=timeline, margin=margin, game_seconds=G.game_seconds if G.parsed else 2400,
                              periods=G.final_period))


def _round(value):
    return None if value is None else round(value, 1)


# ------------------------------------------------------------------ evidence

def store_evidence(store, floor=EVIDENCE_FLOOR, token_budget=EVIDENCE_TOKEN_BUDGET, full=False):
    """Evidence items for the model: every core metric, then the rest by
    salience above ``floor`` until about ``token_budget`` tokens. Metrics below
    their minimum sample are never included. ``full`` skips the salience cut
    (deep dives)."""
    if not store:
        return []
    usable = [m for m in store.get('metrics', []) if not m.get('below_min_sample')]
    core = [m for m in usable if BY_KEY[m['group']].core]
    rest = sorted((m for m in usable if not BY_KEY[m['group']].core and (full or m['salience'] >= floor)),
                  key=lambda m: -m['salience'])
    items, used = [], 0
    for metric in core + rest:
        cost = (len(metric['text']) + len(metric['label']) + 60) // 4
        if not full and metric not in core and used + cost > token_budget:
            continue
        used += cost
        item = dict(id=metric['id'], label=metric['label'], value=metric['text'],
                    source=f"Courtside analytics ({source_text(metric['sources'])})", source_date=store.get('date'))
        if metric.get('team'):
            item['team'] = metric['team']
        size = metric.get('sample') or {}
        for key in ('possessions', 'games', 'attempts', 'minutes'):
            if key in size:
                item['sample_size'] = size[key]
                break
        items.append(item)
    return items
