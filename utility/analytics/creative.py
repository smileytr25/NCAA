"""Catalog section 15: impact against production, playmaking, scoring style,
hustle, timing and pressure, and team-level indexes."""
from collections import Counter, defaultdict

from utility.analytics.common import REGULATION, LATE_SECONDS, computes, mean, num, plural, r1, ratio, scaled, stdev
from utility.analytics.lineups import on_off
from utility.analytics.pbp import ZONE_LABELS
from utility.analytics.players import efg, minutes, trouble_spells, ts
from utility.analytics.team import factors, runs_of


def _box_by_name(G, team):
    return {row['player']: row for row in G.box.get(team, []) if minutes(row) > 0}


def _pbp_points(G, team):
    points = Counter()
    for e in G.events:
        if e['team'] == team and e['kind'] in ('shot', 'ft') and e.get('player'):
            points[e['player']] += e['points']
    return points


def _ranks(values):
    """1 = highest. Ties share the better rank."""
    ordered = sorted(values.values(), reverse=True)
    return {key: ordered.index(value) + 1 for key, value in values.items()}


# ------------------------------------------------------------------ impact

@computes('impact.pm_per_point', 'impact.hidden_value', 'impact.rank_vs_usage', 'impact.dependency',
          needs=('pbp', 'lineups', 'box'))
def impact(G, M):
    for team in G.teams:
        side = G.side(team)
        on, _ = on_off(G.stints, team, G.opp(team))
        points = _pbp_points(G, team)
        box = _box_by_name(G, team)
        regulars = {pid: row for pid, row in on.items() if row['on']['minutes'] >= 10}
        per40 = {pid: 40 * row['on']['plus_minus'] / row['on']['minutes'] for pid, row in regulars.items()}
        pts40 = {pid: 40 * points[pid] / row['on']['minutes'] for pid, row in regulars.items()}
        impact_rank, scoring_rank = _ranks(per40), _ranks(pts40)
        usage = {pid: num(box.get(G.name(pid), {}).get('usg_pct')) for pid in regulars}
        usage = {pid: value for pid, value in usage.items() if value is not None}
        usage_rank = _ranks(usage) if usage else {}
        for pid, row in sorted(regulars.items(), key=lambda item: -item[1]['on']['minutes']):
            name, pm, mins = G.name(pid), row['on']['plus_minus'], row['on']['minutes']
            if points[pid]:
                M.add('impact.pm_per_point', ['pm-per-point', side, name], f'{name} plus-minus per point',
                      f'{name}: {pm:+d} with {points[pid]} points ({pm / points[pid]:+.2f} per point)',
                      dict(plus_minus=pm, points=points[pid], per_point=round(pm / points[pid], 2)), team=team,
                      player=name, sample=dict(minutes=mins), salience=scaled(pm / points[pid], 2) * .5)
            gap = scoring_rank[pid] - impact_rank[pid]
            M.add('impact.hidden_value', ['hidden-value', side, name], f'{name} hidden-value gap',
                  f'{name}: {per40[pid]:+.1f} margin per 40 minutes on the floor (#{impact_rank[pid]} on the team) with '
                  f'{pts40[pid]:.1f} points per 40 (#{scoring_rank[pid]}); gap {gap:+d} places',
                  dict(pm_per_40=r1(per40[pid]), points_per_40=r1(pts40[pid]), impact_rank=impact_rank[pid],
                       scoring_rank=scoring_rank[pid], gap=gap), team=team, player=name, sample=dict(minutes=mins),
                  salience=scaled(gap, 6) * .8)
            if pid in usage_rank:
                diff = usage_rank[pid] - impact_rank[pid]
                tag = 'glue player' if diff >= 3 else 'empty usage' if diff <= -3 else 'in line'
                M.add('impact.rank_vs_usage', ['impact-usage', side, name], f'{name} impact against usage',
                      f'{name}: #{impact_rank[pid]} in on-court margin per 40 and #{usage_rank[pid]} in usage '
                      f'({usage[pid]:.1f}%) among {len(usage_rank)} regulars: {tag}',
                      dict(impact_rank=impact_rank[pid], usage_rank=usage_rank[pid], usage=usage[pid], tag=tag),
                      team=team, player=name, sample=dict(minutes=mins), salience=scaled(diff, 5) * .7)
        scored = {G.name(pid): pid for pid in on}
        candidates = [(num(row.get('gmsc')) or -99, name) for name, row in box.items() if name in scored]
        if candidates:
            _, star = max(candidates)
            row = on[scored[star]]
            text = (f'{team} with {star} on the floor: {row["on"]["plus_minus"]:+d} in {row["on"]["minutes"]:.1f} minutes'
                    + (f' ({row["on"]["net_per_100"]:+.1f} per 100)' if row['on']['net_per_100'] is not None else '')
                    + f'; with him off: {row["off"]["plus_minus"]:+d} in {row["off"]["minutes"]:.1f} minutes'
                    + (f' ({row["off"]["net_per_100"]:+.1f} per 100)' if row['off']['net_per_100'] is not None else ''))
            gap = (row['on']['net_per_100'] or 0) - (row['off']['net_per_100'] or 0) if row['off']['possessions'] >= 5 else 0
            M.add('impact.dependency', ['dependency', side], f'{team} dependency on {star}', text,
                  dict(player=star, on=dict(pm=row['on']['plus_minus'], minutes=row['on']['minutes'],
                                            net_per_100=row['on']['net_per_100']),
                       off=dict(pm=row['off']['plus_minus'], minutes=row['off']['minutes'],
                                net_per_100=row['off']['net_per_100'])),
                  team=team, player=star, sample=dict(minutes=row['off']['minutes']), salience=scaled(gap, 50))


# ------------------------------------------------------------------ playmaking

def _assist_points(G, team):
    created = Counter()
    for e in G.events:
        if e['kind'] == 'shot' and e['team'] == team and e['made'] and e.get('assist'):
            created[e['assist']] += e['points']
    return created


@computes('play.ast_vs_season', needs=('box', 'history'))
def assists_vs_season(G, M):
    from utility.analytics.players import season_rows
    for team in G.teams:
        for name, row in _box_by_name(G, team).items():
            season = season_rows(G, team, name)
            ast, tov = num(row.get('ast')) or 0, num(row.get('tov')) or 0
            avg_ast = mean([num(r.get('ast')) for r in season])
            if not season or (ast < 3 and (avg_ast or 0) < 3):
                continue
            pct, season_pct = num(row.get('ast_pct')), mean([num(r.get('ast_pct')) for r in season])
            season_tov = sum(num(r.get('tov')) or 0 for r in season)
            season_ratio = sum(num(r.get('ast')) or 0 for r in season) / season_tov if season_tov else None
            text = f'{name}: {plural(int(ast), "assist")}, {plural(int(tov), "turnover")}'
            if pct is not None and season_pct is not None:
                text += f'; assist rate {pct:.1f}% vs {season_pct:.1f}% season'
            if season_ratio is not None:
                text += f'; season assist-to-turnover {season_ratio:.2f} over {len(season)} games'
            M.add('play.ast_vs_season', ['assists-season', G.side(team), name], f'{name} playmaking against season', text,
                  dict(assists=ast, turnovers=tov, ast_pct=pct, season_ast_pct=r1(season_pct),
                       season_ast_to=round(season_ratio, 2) if season_ratio is not None else None),
                  team=team, player=name, sample=dict(games=len(season)),
                  salience=scaled((pct or 0) - (season_pct or pct or 0), 15))


@computes('play.assist_points', 'play.load', 'play.turnover_cost', 'play.concentration', needs=('pbp',))
def playmaking(G, M):
    for team in G.teams:
        side = G.side(team)
        created = _assist_points(G, team)
        assists = Counter(e['assist'] for e in G.events if e['kind'] == 'shot' and e['team'] == team and e['made']
                          and e.get('assist'))
        for pid, pts in created.most_common(5):
            M.add('play.assist_points', ['assist-points', side, G.name(pid)], f'{G.name(pid)} assist points',
                  f'{G.name(pid)} created {pts} points with {plural(assists[pid], "assist")}', dict(points=pts, assists=assists[pid]),
                  team=team, player=G.name(pid), salience=scaled(pts, 20) * .7)
        if G.lineups_ok.get(team):
            on, _ = on_off(G.stints, team, G.opp(team))
            scored = _pbp_points(G, team)
            for pid, row in on.items():
                mins, team_pts = row['on']['minutes'], row['on']['points_for']
                load = scored[pid] + created[pid]
                if mins < 10 or not team_pts or not load:
                    continue
                share = 100 * load / team_pts
                M.add('play.load', ['load', side, G.name(pid)], f'{G.name(pid)} playmaking load',
                      f'{G.name(pid)}: {scored[pid]} points plus {created[pid]} assist points = {share:.1f}% of '
                      f'{team}\'s {team_pts} points while he played', dict(points=scored[pid], assist_points=created[pid],
                                                                          team_points_on=team_pts, share=r1(share)),
                      team=team, player=G.name(pid), sample=dict(minutes=mins), salience=scaled(share - 30, 30))
        cost = Counter()
        count = Counter()
        for index, possession in enumerate(G.possessions):
            if possession['offense'] != team or possession['end_kind'] not in ('live_turnover', 'dead_turnover'):
                continue
            turnover = G.events[possession['end_index']]
            nxt = G.possessions[index + 1] if index + 1 < len(G.possessions) else None
            if turnover.get('player') and nxt and nxt['offense'] == G.opp(team):
                cost[turnover['player']] += nxt['points']
                count[turnover['player']] += 1
        for pid, pts in cost.most_common(3):
            if not pts:
                continue
            M.add('play.turnover_cost', ['turnover-cost', side, G.name(pid)], f'{G.name(pid)} turnover cost',
                  f'{G.opp(team)} scored {pts} points on the possessions right after {G.name(pid)}\'s {plural(count[pid], "turnover")}',
                  dict(points=pts, turnovers=count[pid]), team=team, player=G.name(pid), salience=scaled(pts, 10))
        total = sum(assists.values())
        if total:
            top, n = assists.most_common(1)[0]
            share = 100 * n / total
            shape = 'one main creator' if share >= 45 else 'spread out'
            M.add('play.concentration', ['assist-concentration', side], f'{team} assist concentration',
                  f'{team}: {G.name(top)} had {n} of {total} assists ({share:.1f}%) among {len(assists)} passers: {shape}',
                  dict(top=G.name(top), top_assists=n, assists=total, passers=len(assists), share=r1(share), shape=shape),
                  team=team, sample=dict(makes=total), salience=scaled(share - 30, 40) * .6)


# ------------------------------------------------------------------ scoring style

@computes('style.self_created', 'style.zone_efficiency', 'style.streaks', needs=('pbp',))
def scoring_style(G, M):
    for team in G.teams:
        side = G.side(team)
        shots = defaultdict(list)
        for e in G.events:
            if e['kind'] == 'shot' and e['team'] == team and e.get('player'):
                shots[e['player']].append(e)
        for pid, rows in shots.items():
            made = [e for e in rows if e['made']]
            if len(made) < 3:
                continue
            own = sum(e['points'] for e in made if not e.get('assist'))
            total = sum(e['points'] for e in made)
            M.add('style.self_created', ['self-created', side, G.name(pid)], f'{G.name(pid)} self-created scoring',
                  f'{G.name(pid)}: {own} of {total} field-goal points unassisted ({100 * own / total:.1f}%)',
                  dict(unassisted_points=own, fg_points=total, share=r1(100 * own / total)), team=team, player=G.name(pid),
                  sample=dict(makes=len(made)), salience=scaled(total, 25) * .5)
        box = _box_by_name(G, team)
        top = sorted(shots, key=lambda pid: -sum(e['points'] for e in shots[pid]))[:3]
        for pid in top:
            rows = shots[pid]
            by_zone = defaultdict(lambda: [0, 0])
            for e in rows:
                by_zone[e['zone']][1] += 1
                by_zone[e['zone']][0] += int(e['made'])
            pps = sum(e['points'] for e in rows) / len(rows)
            true = ts(box.get(G.name(pid), {}))
            M.add('style.zone_efficiency', ['zone-efficiency', side, G.name(pid)], f'{G.name(pid)} shot efficiency',
                  f'{G.name(pid)}: {pps:.2f} points per shot on {len(rows)} attempts' +
                  (f', true shooting {true:.1f}%' if true is not None else '') + '; ' +
                  ', '.join(f'{ZONE_LABELS[z]} {m}-{a}' for z, (m, a) in sorted(by_zone.items(), key=lambda i: -i[1][1])),
                  dict(points_per_shot=round(pps, 2), attempts=len(rows), ts=r1(true),
                       zones={z: dict(made=m, attempts=a) for z, (m, a) in by_zone.items()}),
                  team=team, player=G.name(pid), sample=dict(attempts=len(rows)), salience=scaled(pps - 1, .6) * .6)
        for pid, rows in shots.items():
            if len(rows) < 5:
                continue
            best_make = best_miss = run = 0
            last = None
            for e in rows:
                run = run + 1 if e['made'] == last else 1
                last = e['made']
                if e['made']:
                    best_make = max(best_make, run)
                else:
                    best_miss = max(best_miss, run)
            gap = _longest_without_basket(G, team, pid, rows)
            M.add('style.streaks', ['streaks', side, G.name(pid)], f'{G.name(pid)} streaks',
                  f'{G.name(pid)}: longest make streak {best_make}, longest miss streak {best_miss}; longest stretch without '
                  f'a field goal {gap // 60}:{gap % 60:02d} of {"his floor time" if G.lineups_ok.get(team) else "game time"}',
                  dict(make_streak=best_make, miss_streak=best_miss, seconds_without_fg=gap,
                       clock='floor' if G.lineups_ok.get(team) else 'game'),
                  team=team, player=G.name(pid), sample=dict(attempts=len(rows)),
                  salience=max(scaled(best_miss - 3, 6), scaled(best_make - 2, 5)) * .6)


def _longest_without_basket(G, team, pid, shots):
    """Longest stretch between his made field goals (from his first time on
    the floor), counted in floor seconds when lineups are reliable."""
    makes = [e['elapsed'] for e in shots if e['made']]
    if G.lineups_ok.get(team):
        def floor(a, b):
            return sum(max(0, min(s['end'], b) - max(s['start'], a)) for s in G.stints if pid in s['lineup'][team])
        first_on = next((s['start'] for s in G.stints if pid in s['lineup'][team]), 0)
        marks = [first_on] + makes + [G.game_seconds]
        return int(max(floor(a, b) for a, b in zip(marks, marks[1:])))
    marks = [0] + makes + [G.game_seconds]
    return int(max(b - a for a, b in zip(marks, marks[1:])))


@computes('style.ft_dependence', needs=('box',))
def ft_dependence(G, M):
    for team in G.teams:
        box = G.team_box[team]
        ftm, pts = num(box.get('team_ftm')), num(box.get('team_pts')) or G.final[team]
        if ftm is None or not pts:
            continue
        heavy = [(num(r.get('ftm')) or 0, name, num(r.get('pts')) or 0) for name, r in _box_by_name(G, team).items()
                 if (num(r.get('pts')) or 0) >= 8]
        heavy = sorted(((ft / p, name, ft, p) for ft, name, p in heavy if p), reverse=True)[:3]
        text = f'{team}: {ftm:.0f} of {pts:.0f} points from free throws ({100 * ftm / pts:.1f}%)'
        if heavy:
            text += '; ' + ', '.join(f'{name} {ft:.0f} of {p:.0f}' for _, name, ft, p in heavy)
        M.add('style.ft_dependence', ['ft-dependence', G.side(team)], f'{team} free-throw dependence', text,
              dict(ft_points=ftm, points=pts, share=r1(100 * ftm / pts),
                   players=[dict(player=name, ft_points=ft, points=p) for _, name, ft, p in heavy]),
              team=team, sample=dict(points=pts), salience=scaled(100 * ftm / pts - 18, 15))


# ------------------------------------------------------------------ hustle

@computes('hustle.rebound_share', 'hustle.putbacks', 'hustle.steal_transition', needs=('pbp',))
def hustle(G, M):
    for team in G.teams:
        side = G.side(team)
        rebounds = [e for e in G.events if e['kind'] == 'rebound' and e.get('offensive') is not None]
        if G.lineups_ok.get(team):
            on, _ = on_off(G.stints, team, G.opp(team))
            for pid, row in on.items():
                if row['on']['minutes'] < 10:
                    continue
                available = [e for e in rebounds if e.get('stint') is not None and pid in G.stints[e['stint']]['lineup'][team]]
                mine = sum(1 for e in available if e.get('player') == pid)
                if not available:
                    continue
                share = 100 * mine / len(available)
                M.add('hustle.rebound_share', ['rebound-share', side, G.name(pid)], f'{G.name(pid)} rebound share',
                      f'{G.name(pid)} grabbed {mine} of {len(available)} rebounds available while he played ({share:.1f}%)',
                      dict(rebounds=mine, available=len(available), share=r1(share)), team=team, player=G.name(pid),
                      sample=dict(minutes=row['on']['minutes']), salience=scaled(share - 10, 15) * .7)
        orebs = Counter(e['player'] for e in rebounds if e['team'] == team and e.get('offensive') and e.get('player'))
        putback = Counter()
        for e in G.events:
            if e.get('putback') and e['team'] == team:
                putback[e['player']] += e['points']
        for pid, n in orebs.most_common(3):
            M.add('hustle.putbacks', ['putbacks', side, G.name(pid)], f'{G.name(pid)} putbacks',
                  f'{G.name(pid)}: {putback[pid]} putback points from {n} offensive rebounds ({putback[pid] / n:.2f} per rebound)',
                  dict(points=putback[pid], offensive_rebounds=n, per_rebound=round(putback[pid] / n, 2)), team=team,
                  player=G.name(pid), salience=scaled(putback[pid], 8) * .6)
        steals = Counter()
        for index, possession in enumerate(G.possessions):
            if possession['offense'] == team and possession['transition'] and possession['start_kind'] == 'live_turnover':
                prior = G.possessions[index - 1] if index else None
                if prior and prior['end_kind'] == 'live_turnover':
                    stealer = G.events[prior['end_index']].get('stolen_by')
                    if stealer and possession['transition_points']:
                        steals[stealer] += possession['transition_points']
        for pid, pts in steals.most_common(3):
            M.add('hustle.steal_transition', ['steal-transition', side, G.name(pid)], f'{G.name(pid)} steals into points',
                  f'{G.name(pid)}\'s steals led directly to {pts} transition points', dict(points=pts), team=team,
                  player=G.name(pid), salience=scaled(pts, 8) * .6)


@computes('hustle.per40', needs=('box',))
def per40(G, M):
    for team in G.teams:
        for name, row in _box_by_name(G, team).items():
            mp = minutes(row)
            if mp < 10:
                continue
            stocks = (num(row.get('stl')) or 0) + (num(row.get('blk')) or 0)
            pf = num(row.get('pf')) or 0
            if not stocks and pf < 4:
                continue
            M.add('hustle.per40', ['per40', G.side(team), name], f'{name} defensive events per 40',
                  f'{name}: {stocks:.0f} steals plus blocks ({40 * stocks / mp:.1f} per 40) and {pf:.0f} fouls '
                  f'({40 * pf / mp:.1f} per 40) in {mp:.0f} minutes',
                  dict(stocks=stocks, stocks_per_40=r1(40 * stocks / mp), fouls=pf, fouls_per_40=r1(40 * pf / mp)),
                  team=team, player=name, sample=dict(minutes=mp), salience=scaled(40 * stocks / mp, 8) * .6)


# ------------------------------------------------------------------ timing and pressure

@computes('timing.clutch_share', 'timing.half_swing', 'timing.run_roles', 'timing.after_lead_change', needs=('pbp',))
def timing(G, M):
    late_start = REGULATION - LATE_SECONDS
    for team in G.teams:
        side = G.side(team)
        total, late = Counter(), Counter()
        halves = defaultdict(lambda: [0, 0])
        for e in G.events:
            if e['team'] == team and e['kind'] in ('shot', 'ft') and e.get('player') and e['points']:
                total[e['player']] += e['points']
                if e['elapsed'] > late_start:
                    late[e['player']] += e['points']
                halves[e['player']][0 if e['period'] == 1 else 1] += e['points']
        team_total, team_late = sum(total.values()), sum(late.values())
        if team_late:
            for pid, pts in late.most_common(3):
                share, overall = 100 * pts / team_late, 100 * total[pid] / team_total
                M.add('timing.clutch_share', ['clutch-share', side, G.name(pid)], f'{G.name(pid)} late scoring share',
                      f'{G.name(pid)}: {pts} of {team}\'s {team_late} points in the final 5 minutes ({share:.1f}%) vs '
                      f'{overall:.1f}% of its points overall', dict(late=pts, team_late=team_late, share=r1(share),
                                                                     overall=r1(overall)),
                      team=team, player=G.name(pid), salience=scaled(share - overall, 30) * (.9 if G.margin <= 8 else .4))
        swings = sorted(halves.items(), key=lambda item: -abs(item[1][1] - item[1][0]))[:2]
        for pid, (first, second) in swings:
            if abs(second - first) < 6:
                continue
            M.add('timing.half_swing', ['half-swing', side, G.name(pid)], f'{G.name(pid)} half-to-half swing',
                  f'{G.name(pid)}: {first} points in the first half, {second} after it ({second - first:+d})',
                  dict(first_half=first, after=second, swing=second - first), team=team, player=G.name(pid),
                  salience=scaled(second - first, 15) * .6)
    found, _ = runs_of(G)
    for number, run in enumerate(found, 1):
        parts = [f'{G.name(run["starter"])} started {run["team"]}\'s {run["points"]}-0 run']
        if run.get('stopper'):
            parts.append(f'{G.name(run["stopper"])} ended it at {G.at(run["stopped_at"])}')
        else:
            parts.append('it ran to the final horn')
        M.add('timing.run_roles', ['run-roles', number], f'Who started and stopped the {run["points"]}-0 run',
              '; '.join(parts), dict(starter=G.name(run['starter']), stopper=G.name(run['stopper']) if run.get('stopper') else None),
              team=run['team'], salience=scaled(run['points'], 16) * .5)
    rows = G.scoring()
    leader, changes = None, []
    for row in rows:
        margin = row['score'][G.away] - row['score'][G.home]
        now = G.away if margin > 0 else G.home if margin < 0 else None
        if now and leader and now != leader:
            changes.append(row)
        if now:
            leader = now
    if changes:
        # Windows overlap when lead changes come in bursts; count each point once.
        after = {team: 0 for team in G.teams}
        for e in G.events:
            if e['kind'] in ('shot', 'ft') and e['team'] in after and \
                    any(row['elapsed'] < e['elapsed'] <= row['elapsed'] + 120 for row in changes):
                after[e['team']] += e['points']
        M.add('timing.after_lead_change', ['after-lead-change'], 'Scoring after lead changes',
              f'In the 2 minutes after each of the {len(changes)} lead changes, {G.away} scored {after[G.away]} and '
              f'{G.home} {after[G.home]} in total', dict(lead_changes=len(changes), points=after),
              salience=scaled(after[G.away] - after[G.home], 15) * .6)


@computes('timing.foul_sit', needs=('pbp', 'lineups'))
def foul_sit(G, M):
    for team in G.teams:
        for spell in trouble_spells(G, team):
            if not spell['seconds_sat']:
                continue
            name = G.name(spell['player'])
            M.add('timing.foul_sit', ['foul-sit', G.side(team), name, spell['label']], f'{team} while {name} sat with fouls',
                  f'{team} went {spell["net_while_sat"]:+d} in the {spell["seconds_sat"] // 60}:{spell["seconds_sat"] % 60:02d} '
                  f'{name} sat after {spell["label"]} ({spell["at"]})',
                  dict(net=spell['net_while_sat'], seconds=spell['seconds_sat'], player=name), team=team, player=name,
                  sample=dict(minutes=round(spell['seconds_sat'] / 60, 1)), salience=scaled(spell['net_while_sat'], 10))


# ------------------------------------------------------------------ team indexes

def _start_score(G):
    """Running score at each possession's start."""
    scores, score, cursor = [], {t: 0 for t in G.teams}, 0
    rows = G.scoring()
    for possession in G.possessions:
        while cursor < len(rows) and rows[cursor]['elapsed'] < possession['start']:
            score = rows[cursor]['score']
            cursor += 1
        scores.append(dict(score))
    return scores


@computes('index.possession_value', 'index.lead_protection', 'index.bounce_back', needs=('pbp',))
def indexes(G, M):
    starts = _start_score(G)
    for team in G.teams:
        side, opp = G.side(team), G.opp(team)
        own = [p for p in G.possessions if p['offense'] == team]
        parts, value = [], {}
        for label, test in (('first half', lambda p: p['period'] == 1), ('second half', lambda p: p['period'] == 2),
                            ('final 5 minutes', lambda p: p['start'] >= REGULATION - LATE_SECONDS)):
            rows = [p for p in own if test(p)]
            if rows:
                ppp = sum(p['points'] for p in rows) / len(rows)
                parts.append(f'{label} {ppp:.2f} on {len(rows)}')
                value[label] = dict(ppp=round(ppp, 2), possessions=len(rows))
        M.add('index.possession_value', ['possession-value', side], f'{team} points per possession by phase',
              f'{team} points per possession: ' + '; '.join(parts), value, team=team,
              salience=scaled((value.get('final 5 minutes', {}).get('ppp') or 1) - 1, .6) * .6)
        buckets = {'up 8+': [0, 0, 0, 0], 'within 3': [0, 0, 0, 0]}  # for, poss, against, poss
        for possession, score in zip(G.possessions, starts):
            lead = score[team] - score[opp]
            bucket = 'up 8+' if lead >= 8 else 'within 3' if abs(lead) <= 3 else None
            if not bucket:
                continue
            if possession['offense'] == team:
                buckets[bucket][0] += possession['points']
                buckets[bucket][1] += 1
            else:
                buckets[bucket][2] += possession['points']
                buckets[bucket][3] += 1
        if buckets['up 8+'][1] + buckets['up 8+'][3]:
            def net(b):
                return (100 * b[0] / b[1] if b[1] else 0) - (100 * b[2] / b[3] if b[3] else 0)
            up, close = buckets['up 8+'], buckets['within 3']
            M.add('index.lead_protection', ['lead-protection', side], f'{team} with a lead of 8+',
                  f'{team} with a lead of 8 or more: {up[0]} points on {up[1]} possessions, allowed {up[2]} on {up[3]} '
                  f'({net(up):+.1f} per 100); within one possession: {net(close):+.1f} per 100 over {close[1] + close[3]} possessions',
                  dict(up8=dict(points=up[0], possessions=up[1], allowed=up[2], opp_possessions=up[3], net_per_100=r1(net(up))),
                       within3=dict(net_per_100=r1(net(close)), possessions=close[1] + close[3])),
                  team=team, sample=dict(possessions=up[1] + up[3]), salience=scaled(net(up), 60) * .6)
        half = {t: sum(e['points'] for e in G.events if e['team'] == t and e['kind'] in ('shot', 'ft') and e['period'] == 1)
                for t in G.teams}
        if half[team] < half[opp]:
            early = {t: sum(e['points'] for e in G.events if e['team'] == t and e['kind'] in ('shot', 'ft')
                            and 1200 < e['elapsed'] <= 1500) for t in G.teams}
            M.add('index.bounce_back', ['bounce-back', side], f'{team} out of halftime',
                  f'{team} trailed {half[team]}-{half[opp]} at the break and outscored {opp} {early[team]}-{early[opp]} '
                  f'in the first 5 minutes of the second half' if early[team] > early[opp] else
                  f'{team} trailed {half[team]}-{half[opp]} at the break and was outscored {early[opp]}-{early[team]} '
                  f'in the first 5 minutes of the second half' if early[team] < early[opp] else
                  f'{team} trailed {half[team]}-{half[opp]} at the break and the first 5 minutes of the second half '
                  f'were even at {early[team]}-{early[opp]}',
                  dict(halftime=half, first5=early), team=team, salience=scaled(early[team] - early[opp], 10) * .7)


@computes('index.consistency', needs=('box', 'history'))
def consistency(G, M):
    for team in G.teams:
        rows = G.season_rows(team)
        ortg = [ratio(num(r.get('team_pts')), num(r.get('team_poss'))) for r in rows]
        drtg = [ratio(num(r.get('opponent_pts')), num(r.get('opponent_poss'))) for r in rows]
        sd_o, sd_d = stdev(ortg), stdev(drtg)
        if sd_o is None or sd_d is None:
            continue
        floor_o, floor_d = max(sd_o, 6.0), max(sd_d, 6.0)  # z-scores use at least 6 points per 100.
        box = G.team_box[team]
        game_o = ratio(num(box.get('team_pts')), num(box.get('team_poss')))
        game_d = ratio(num(box.get('opponent_pts')), num(box.get('opponent_poss')))
        if game_o is None or game_d is None:
            continue
        z_o = (game_o - mean(ortg)) / floor_o if game_o is not None else None
        z_d = (game_d - mean(drtg)) / floor_d if game_d is not None else None
        text = (f'{team} season offensive efficiency {mean(ortg):.1f} ± {sd_o:.1f} per 100 and defensive {mean(drtg):.1f} ± '
                f'{sd_d:.1f} over {len(rows)} games; this game {game_o:.1f} and {game_d:.1f}')
        if z_o is not None and z_d is not None:
            text += f' ({z_o:+.1f} and {z_d:+.1f} standard deviations, with spreads under 6 per 100 treated as 6)'
        M.add('index.consistency', ['consistency', G.side(team)], f'{team} consistency', text,
              dict(ortg_mean=r1(mean(ortg)), ortg_sd=r1(sd_o), drtg_mean=r1(mean(drtg)), drtg_sd=r1(sd_d),
                   game_ortg=r1(game_o), game_drtg=r1(game_d), z_off=r1(z_o), z_def=r1(z_d)),
              team=team, sample=dict(games=len(rows)), salience=max(scaled(z_o, 3), scaled(z_d, 3)))


__all__ = ['efg', 'factors']
