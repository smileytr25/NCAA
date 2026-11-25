"""Team-level metrics: game shape, efficiency, shot profile, pace and style,
runs and droughts, down the stretch, balance and possession battles."""
from collections import Counter, defaultdict

from utility.analytics.common import (LATE_SECONDS, REGULATION, computes, f1, gini, mean, num, pct_text, plural, r1,
                                      ratio, scaled, signed)
from utility.analytics.pbp import ZONE_LABELS, ZONES, period_start
from utility.team_analytics import four_factors

FACTORS = (('efg', 'eFG%', 1), ('tov', 'TO%', -1), ('orb', 'OREB%', 1), ('ftr', 'FT rate', 1))
FACTOR_WEIGHTS = {'efg': .4, 'tov': .25, 'orb': .2, 'ftr': .15}


def game_type(margin, overtime):
    if overtime:
        return 'overtime game'
    return ('nailbiter' if margin <= 3 else 'close game' if margin <= 6 else 'comfortable win' if margin <= 12
            else 'decisive win' if margin <= 19 else 'rout')


def season_totals(rows):
    """Pool matchups rows into one row of totals (``team_*``/``opponent_*``)."""
    keys = {key for row in rows for key in row if key.startswith(('team_', 'opponent_'))}
    totals = {}
    for key in keys:
        values = [num(row.get(key)) for row in rows]
        totals[key] = sum(values) if values and all(v is not None for v in values) else None
    return totals


def factors(row):
    return four_factors(row)


def allowed(row):
    return four_factors(row, 'opponent', 'team')


# ------------------------------------------------------------------ game shape

@computes('shape.result', needs=('box',))
def result(G, M):
    overtime = G.final_period - 2 if G.parsed else 0
    kind = game_type(G.margin, overtime)
    text = (f'{G.winner} beat {G.loser} {G.final[G.winner]}-{G.final[G.loser]}, a {G.margin}-point '
            f'{"win in " + str(overtime) + " overtime" + ("s" if overtime > 1 else "") if overtime else kind}')
    M.add('shape.result', ['game-result'], 'Final margin and game type', text,
          dict(winner=G.winner, margin=G.margin, game_type=kind, overtimes=overtime), salience=1)


def _lead_timeline(G):
    """Seconds each team led and the running margin (away minus home)."""
    rows = G.scoring()
    ahead = {G.away: 0, G.home: 0, None: 0}
    last_elapsed, margin = 0, 0
    for row in rows:
        leader = G.away if margin > 0 else G.home if margin < 0 else None
        ahead[leader] += row['elapsed'] - last_elapsed
        last_elapsed = row['elapsed']
        margin = row['score'][G.away] - row['score'][G.home]
    leader = G.away if margin > 0 else G.home if margin < 0 else None
    ahead[leader] += G.game_seconds - last_elapsed
    return rows, ahead


@computes('shape.leads', 'shape.halves', 'shape.winner_path', 'shape.decisive', needs=('pbp',))
def shape(G, M):
    rows, ahead = _lead_timeline(G)
    leader, changes, ties = None, 0, 0
    largest = {G.away: (0, None), G.home: (0, None)}
    for row in rows:
        margin = row['score'][G.away] - row['score'][G.home]
        now = G.away if margin > 0 else G.home if margin < 0 else None
        if now is None and leader is not None:
            ties += 1
        if now and leader and now != leader:
            changes += 1
        if now:
            leader = now
            if abs(margin) > largest[now][0]:
                largest[now] = (abs(margin), row)
    total = G.game_seconds
    parts = [f'{changes} lead changes and {ties} ties']
    for team in G.teams:
        size, row = largest[team]
        parts.append(f'{team} largest lead {size}' + (f' ({G.at(row["elapsed"])}, {row["score"][G.away]}-{row["score"][G.home]})'
                                                      if row else ''))
    shares = {team: round(100 * ahead[team] / total, 1) for team in G.teams}
    tied = round(100 * ahead[None] / total, 1)
    parts.append(f'{G.away} led for {shares[G.away]}% of the game, {G.home} for {shares[G.home]}%, tied {tied}%')
    M.add('shape.leads', ['lead-changes'], 'Lead changes, ties and time ahead', '; '.join(parts),
          dict(lead_changes=changes, ties=ties, largest={t: largest[t][0] for t in G.teams}, pct_ahead=shares, pct_tied=tied),
          salience=.6 + scaled(changes, 15) * .4)

    # Halves.
    by_period = defaultdict(lambda: {G.away: 0, G.home: 0})
    for row in rows:
        by_period[min(row['event']['period'], 3)][row['team']] += row['points']
    half = by_period[1]
    second = by_period[2]
    text = (f'Halftime: {G.away} {half[G.away]}, {G.home} {half[G.home]}; second half: {G.away} {second[G.away]}, '
            f'{G.home} {second[G.home]}')
    if G.final_period > 2:
        text += f'; overtime: {G.away} {by_period[3][G.away]}, {G.home} {by_period[3][G.home]}'
    M.add('shape.halves', ['halves'], 'Scoring by half', text,
          dict(halftime=dict(half), second_half=dict(second), overtime=dict(by_period[3]) if G.final_period > 2 else None),
          salience=.9)

    # Winner's path.
    winner, loser = G.winner, G.loser
    deficit, deficit_row, last_trailing, first_lead = 0, None, None, None
    for row in rows:
        diff = row['score'][winner] - row['score'][loser]
        if -diff > deficit:
            deficit, deficit_row = -diff, row
        if diff < 0:
            last_trailing = row
        if diff > 0 and first_lead is None:
            first_lead = row
    never_trailed_or_tied = all(row['score'][winner] > row['score'][loser] for row in rows[rows.index(first_lead):]) \
        if first_lead else False
    wire = never_trailed_or_tied and deficit == 0 and rows and rows[0]['team'] == winner
    text = f'{winner} trailed by as many as {deficit}' + (f' ({G.at(deficit_row["elapsed"])})' if deficit_row else '') \
        if deficit else f'{winner} never trailed'
    if last_trailing:
        text += f'; last trailed at {G.at(last_trailing["elapsed"])} ({last_trailing["score"][G.away]}-{last_trailing["score"][G.home]})'
    if wire:
        text += '; led wire to wire'
    M.add('shape.winner_path', ['winner-path'], "Winner's largest deficit and last time trailing", text,
          dict(largest_deficit=deficit, last_trailing=G.at(last_trailing['elapsed']) if last_trailing else None,
               wire_to_wire=wire), team=winner, salience=.5 + scaled(deficit, 15) * .5)

    # Decisive moment.
    last_close = None
    for row in rows:
        if abs(row['score'][G.away] - row['score'][G.home]) <= 3:
            last_close = row
    if G.margin <= 3:
        text = f'{loser} was within one possession at the final horn'
        value = dict(at='final', within_until_end=True)
    elif last_close:
        index = rows.index(last_close)
        nxt = rows[index + 1] if index + 1 < len(rows) else None
        text = (f'{loser} was last within one possession at {G.at(last_close["elapsed"])} '
                f'({last_close["score"][G.away]}-{last_close["score"][G.home]})')
        if nxt:
            text += f'; {nxt["event"]["text"]} at {G.at(nxt["elapsed"])} made it {nxt["score"][G.away]}-{nxt["score"][G.home]}'
        value = dict(at=G.at(last_close['elapsed']), elapsed=last_close['elapsed'], within_until_end=False)
    else:
        text = f'{loser} was never within one possession after the first score'
        value = dict(at=None, within_until_end=False)
    M.add('shape.decisive', ['decisive-moment'], 'Decisive moment', text, value, team=loser, salience=.85)


# ------------------------------------------------------------------ efficiency

def _half_possessions(G, team, period):
    return sum(1 for p in G.possessions if p['offense'] == team and min(p['period'], 3) == period)


@computes('eff.ppp', needs=('box',))
def ppp(G, M):
    for team in G.teams:
        poss = G.possession_count(team)
        if not poss:
            continue
        points = G.final[team]
        text = f'{team}: {points / poss:.2f} points per possession ({100 * points / poss:.1f} per 100) on {poss:.0f} possessions'
        halves = {}
        if G.has_pbp and G.poss_ok:
            for period, label in ((1, 'first half'), (2, 'second half'), (3, 'overtime')):
                count = _half_possessions(G, team, period)
                pts = sum(p['points'] for p in G.possessions if p['offense'] == team and min(p['period'], 3) == period)
                if count:
                    halves[label] = dict(points=pts, possessions=count, per_100=r1(100 * pts / count))
                    text += f'; {label} {pts} on {count} ({100 * pts / count:.1f} per 100)'
        source = 'play-by-play' if G.poss_ok else 'box-score estimate'
        M.add('eff.ppp', ['ppp', G.side(team)], f'{team} points per possession', text + f' ({source} possessions)',
              dict(points=points, possessions=r1(poss), ppp=round(points / poss, 3), per_100=r1(100 * points / poss),
                   halves=halves, possession_source=source), team=team, sample=dict(possessions=poss), salience=.9)


@computes('eff.four_factors', 'eff.deciding', needs=('box',))
def four(G, M):
    values = {team: factors(G.team_box[team]) for team in G.teams}
    for team in G.teams:
        v = values[team]
        text = (f'{team}: eFG% {f1(v["efg"])}, TO% {f1(v["tov"])}, OREB% {f1(v["orb"])}, FT rate {f1(v["ftr"])}')
        M.add('eff.four_factors', ['four-factors', G.side(team)], f'{team} four factors', text,
              {k: r1(x) for k, x in v.items()}, team=team, salience=1)
    won = {team: [] for team in G.teams}
    weighted = {team: 0.0 for team in G.teams}
    for key, label, sign in FACTORS:
        a, b = values[G.away][key], values[G.home][key]
        if a is None or b is None or a == b:
            continue
        best = G.away if (a - b) * sign > 0 else G.home
        won[best].append(label)
        weighted[best] += FACTOR_WEIGHTS[key] * abs(a - b)
    winner = G.winner
    text = (f'{winner} won {len(won[winner])} of 4 factors ({", ".join(won[winner]) or "none"}); '
            f'{G.loser} won {len(won[G.loser])} ({", ".join(won[G.loser]) or "none"})')
    if len(won[winner]) < len(won[G.loser]):
        text += f'; {winner} won while losing more factors'
    M.add('eff.deciding', ['deciding-factors'], 'Which factors decided the game', text,
          dict(won={t: won[t] for t in G.teams}, winner_lost_more=len(won[winner]) < len(won[G.loser])),
          salience=1)


@computes('eff.factors_vs_season', needs=('box', 'history'))
def factors_vs_season(G, M):
    for team in G.teams:
        rows = G.season_rows(team)
        if not rows:
            continue
        season = factors(season_totals(rows))
        game = factors(G.team_box[team])
        opponent = G.opp(team)
        kp = G.kenpom.get(opponent) or {}
        parts, diffs = [], {}
        for key, label, sign in FACTORS:
            if game[key] is None or season[key] is None:
                continue
            diffs[key] = game[key] - season[key]
            parts.append(f'{label} {f1(game[key])} vs {f1(season[key])} season ({signed(diffs[key], 1)})')
        if not parts:
            continue
        rank = (f'; opponent {opponent} KenPom #{kp["kenpom_rank"]} (defense #{kp.get("def_rating_rank") or "—"})'
                if kp.get('kenpom_rank') else '')
        M.add('eff.factors_vs_season', ['factors-vs-season', G.side(team)], f'{team} factors against season',
              f'{team}: ' + '; '.join(parts) + f' over {len(rows)} earlier games' + rank,
              dict(game={k: r1(v) for k, v in game.items()}, season={k: r1(v) for k, v in season.items()},
                   diff={k: r1(v) for k, v in diffs.items()}, opponent_kenpom_rank=kp.get('kenpom_rank'),
                   opponent_def_rank=kp.get('def_rating_rank')),
              team=team, sample=dict(games=len(rows)), compare=dict(season_games=len(rows)),
              salience=max(scaled(diffs.get('efg'), 12), scaled(diffs.get('tov'), 8), scaled(diffs.get('orb'), 15)))


# ------------------------------------------------------------------ shot profile

def _shots(G, team):
    return [e for e in G.events if e['kind'] == 'shot' and e['team'] == team]


@computes('shots.zone_mix', 'shots.zone_pct', needs=('pbp',))
def zones(G, M):
    for team in G.teams:
        shots = _shots(G, team)
        counts = {z: [0, 0] for z in ZONES + ('two_unknown', 'three_unknown')}
        for shot in shots:
            counts[shot['zone']][1] += 1
            counts[shot['zone']][0] += int(shot['made'])
        used = [z for z in counts if counts[z][1]]
        total = len(shots)
        mix = '; '.join(f'{ZONE_LABELS[z]} {counts[z][1]} ({100 * counts[z][1] / total:.1f}%)' for z in used)
        M.add('shots.zone_mix', ['zone-mix', G.side(team)], f'{team} shot mix by zone', f'{team} {total} shots: {mix}',
              {z: dict(attempts=counts[z][1], share=r1(100 * counts[z][1] / total)) for z in used},
              team=team, sample=dict(attempts=total), salience=.45)
        for z in used:
            made, attempts = counts[z]
            M.add('shots.zone_pct', ['zone-pct', G.side(team), z], f'{team} shooting {ZONE_LABELS[z]}',
                  f'{team} {ZONE_LABELS[z]}: {pct_text(made, attempts)}',
                  dict(zone=z, made=made, attempts=attempts, pct=r1(100 * made / attempts)),
                  team=team, sample=dict(attempts=attempts), salience=.3 + scaled(attempts, 30) * .3)


@computes('shots.assisted', 'shots.types', 'shots.putbacks', 'shots.transition', needs=('pbp',))
def shot_detail(G, M):
    for team in G.teams:
        side = G.side(team)
        made = [s for s in _shots(G, team) if s['made']]
        assisted = sum(1 for s in made if s.get('assist'))
        if made:
            players = defaultdict(lambda: [0, 0])
            for shot in made:
                players[shot['player']][0 if shot.get('assist') else 1] += 1
            top = sorted(((a + u, G.name(pid), a, u) for pid, (a, u) in players.items() if a + u >= 3), reverse=True)[:4]
            text = (f'{team}: {assisted} of {len(made)} field goals assisted ({100 * assisted / len(made):.1f}%)' +
                    ('; ' + ', '.join(f'{name} {a} assisted, {u} unassisted' for _, name, a, u in top) if top else ''))
            M.add('shots.assisted', ['assisted', side], f'{team} assisted makes', text,
                  dict(assisted=assisted, made=len(made), pct=r1(100 * assisted / len(made)),
                       players={name: dict(assisted=a, unassisted=u) for _, name, a, u in top}),
                  team=team, sample=dict(makes=len(made)), salience=scaled(abs(100 * assisted / len(made) - 50), 30))
        kinds = Counter()
        makes = Counter()
        for shot in _shots(G, team):
            kinds[shot['shot_type']] += 1
            makes[shot['shot_type']] += int(shot['made'])
        order = ('dunk', 'layup', 'tip', 'hook', 'jumper')
        M.add('shots.types', ['shot-types', side], f'{team} shot types',
              f'{team}: ' + '; '.join(f'{kind}s {pct_text(makes[kind], kinds[kind])}' for kind in order if kinds[kind]),
              {kind: dict(made=makes[kind], attempts=kinds[kind]) for kind in order if kinds[kind]}, team=team,
              salience=.3 + scaled(makes['dunk'], 10) * .3)
        putbacks, putback_points = _putbacks(G, team)
        second = sum(p['second_chance_points'] for p in G.possessions if p['offense'] == team)
        orebs = sum(p['offensive_rebounds'] for p in G.possessions if p['offense'] == team)
        M.add('shots.putbacks', ['putbacks', side], f'{team} putbacks and second-chance points',
              f'{team}: {second} second-chance points after {orebs} offensive rebounds; '
              f'{putback_points} points on {len(putbacks)} putback attempts',
              dict(second_chance_points=second, offensive_rebounds=orebs, putback_attempts=len(putbacks),
                   putback_points=putback_points), team=team, salience=scaled(second, 20))
        trans = [p for p in G.possessions if p['offense'] == team and p['transition']]
        points = sum(p['transition_points'] for p in trans)
        M.add('shots.transition', ['transition', side], f'{team} transition points',
              f'{team}: {points} transition points on {len(trans)} shots within 8 seconds of a steal or defensive rebound',
              dict(points=points, chances=len(trans)), team=team, salience=scaled(points, 20))


def _putbacks(G, team):
    """A putback is a shot by the offensive rebounder within 4 seconds."""
    found, points = [], 0
    last_oreb = None
    for event in G.events:
        if event['kind'] == 'rebound' and event['team'] == team and event.get('offensive') and event.get('player'):
            last_oreb = event
        elif event['kind'] == 'shot' and event['team'] == team:
            if last_oreb and event['player'] == last_oreb['player'] and 0 <= event['elapsed'] - last_oreb['elapsed'] <= 4:
                found.append(event)
                event['putback'] = True
                points += event['points']
            last_oreb = None
    return found, points


@computes('shots.three_rate', needs=('box', 'history'))
def three_rate(G, M):
    for team in G.teams:
        rows = G.season_rows(team)
        box = G.team_box[team]
        game = ratio(num(box.get('team_fg3a')), num(box.get('team_fga')))
        season_box = season_totals(rows)
        season = ratio(season_box.get('team_fg3a'), season_box.get('team_fga'))
        paint = G.espn_team_stat(team, 'pointsInPaint')
        text = f'{team}: {f1(game)}% of shots from three vs {f1(season)}% over {len(rows)} earlier games'
        if paint is not None:
            text += f'; {paint} points in the paint ({100 * paint / G.final[team]:.1f}% of points; no season paint baseline)'
        M.add('shots.three_rate', ['three-rate', G.side(team)], f'{team} three-point rate against season', text,
              dict(game=r1(game), season=r1(season), paint_points=paint), team=team, sample=dict(games=len(rows)),
              compare=dict(season=r1(season)), salience=scaled((game or 0) - (season or game or 0), 15))


@computes('shots.luck', needs=('box', 'history'))
def luck(G, M):
    for team in G.teams:
        rows = G.season_rows(team)
        totals, box = season_totals(rows), G.team_box[team]
        for key, label, made_key, att_key in (('three', '3P%', 'fg3m', 'fg3a'), ('ft', 'FT%', 'ftm', 'fta')):
            made, attempts = num(box.get(f'team_{made_key}')), num(box.get(f'team_{att_key}'))
            season = ratio(totals.get(f'team_{made_key}'), totals.get(f'team_{att_key}'))
            game = ratio(made, attempts)
            if game is None or season is None:
                continue
            diff = game - season
            M.add('shots.luck', ['shooting-luck', G.side(team), key], f'{team} {label} against season',
                  f'{team} {label} {pct_text(int(made), int(attempts))} vs {season:.1f}% season ({signed(diff, 1)} points)',
                  dict(made=int(made), attempts=int(attempts), game=r1(game), season=r1(season), diff=r1(diff)),
                  team=team, sample=dict(games=len(rows), attempts=int(attempts)), compare=dict(season=r1(season)),
                  salience=scaled(diff, 20) * min(1, attempts / 20))


# ------------------------------------------------------------------ pace and style

def game_pace(G):
    """Possessions per 40 minutes (average of both offenses)."""
    counts = [G.possession_count(team) for team in G.teams]
    if any(c is None for c in counts):
        return None
    return (sum(counts) / 2) * 2400 / G.game_seconds if G.parsed else sum(counts) / 2


@computes('pace.tempo', needs=('box', 'kenpom'))
def tempo(G, M):
    pace = game_pace(G)
    tempos = {team: num((G.kenpom.get(team) or {}).get('tempo')) for team in G.teams}
    if pace is None or any(v is None for v in tempos.values()):
        return
    closer = min(G.teams, key=lambda team: abs(pace - tempos[team]))
    text = (f'{pace:.1f} possessions per 40 minutes vs KenPom tempo {G.away} {tempos[G.away]:.1f}, {G.home} '
            f'{tempos[G.home]:.1f}; closer to {closer}\'s pace')
    M.add('pace.tempo', ['pace'], 'Pace against KenPom tempo', text,
          dict(pace=r1(pace), tempo={t: r1(v) for t, v in tempos.items()}, closer=closer),
          salience=scaled(abs(tempos[G.away] - tempos[G.home]), 8))


def _label_checks(G, team):
    box, opp_box = G.team_box[team], G.team_box[G.opp(team)]
    ff = factors(box)
    checks = {
        'Fast pace': ('pace', game_pace(G)), 'Deliberate pace': ('pace', game_pace(G)), 'Mid-tempo': ('pace', game_pace(G)),
        'Three-point heavy': ('3PA rate', ratio(num(box.get('team_fg3a')), num(box.get('team_fga')))),
        'Two-point heavy': ('3PA rate', ratio(num(box.get('team_fg3a')), num(box.get('team_fga')))),
        'Assisted scoring': ('assist rate', ratio(num(box.get('team_ast')), num(box.get('team_fgm')))),
        'Second-chance offense': ('OREB%', ff['orb']),
        'Turnover creation': ('opponent TO%', factors(opp_box)['tov']),
        'Gets to the line': ('FTA rate', ratio(num(box.get('team_fta')), num(box.get('team_fga')))),
    }
    return checks


@computes('pace.labels', needs=('box',))
def labels(G, M):
    for team in G.teams:
        style = G.styles.get(team) or {}
        names = style.get('labels') or []
        if not names:
            continue
        checks = _label_checks(G, team)
        parts = []
        for name in names:
            if name in checks and checks[name][1] is not None:
                parts.append(f'{name} (this game {checks[name][0]} {checks[name][1]:.1f})')
            else:
                parts.append(name)
        M.add('pace.labels', ['style-labels', G.side(team)], f'{team} style coming in',
              f'{team} came in labeled ' + ', '.join(parts), dict(labels=names), team=team, salience=.35)


@computes('pace.length', needs=('pbp',))
def possession_length(G, M):
    for team in G.teams:
        parts, value = [], {}
        for period, label in ((1, 'first half'), (2, 'second half')):
            lengths = [p['end'] - p['start'] for p in G.possessions if p['offense'] == team and p['period'] == period]
            if lengths:
                value[label] = r1(mean(lengths))
                parts.append(f'{label} {mean(lengths):.1f} seconds')
        if parts:
            M.add('pace.length', ['possession-length', G.side(team)], f'{team} average possession length',
                  f'{team} average possession: ' + ', '.join(parts), value, team=team,
                  salience=scaled(abs((value.get('first half') or 0) - (value.get('second half') or 0)), 6))


@computes('pace.dominance', needs=('box', 'history', 'kenpom'))
def dominance(G, M):
    """For each measure where the teams' seasons differ, where did the game
    land between them? 1.0 is entirely on that team's terms."""
    seasons = {team: season_totals(G.season_rows(team)) for team in G.teams}
    games = {team: len(G.season_rows(team)) for team in G.teams}
    measures = []
    pace = game_pace(G)
    tempos = {team: num((G.kenpom.get(team) or {}).get('tempo')) for team in G.teams}
    if pace is not None and all(tempos.values()):
        measures.append(('pace', pace, tempos[G.away], tempos[G.home]))
    for team in G.teams:
        opp = G.opp(team)
        own, other = seasons[team], seasons[opp]
        box = G.team_box[team]
        for label, game, a, b in (
            (f'{team} 3PA rate', ratio(num(box.get('team_fg3a')), num(box.get('team_fga'))),
             ratio(own.get('team_fg3a'), own.get('team_fga')), ratio(other.get('opponent_fg3a'), other.get('opponent_fga'))),
            (f'{team} FT rate', factors(box)['ftr'], factors(own)['ftr'], allowed(other)['ftr']),
            (f'{team} OREB%', factors(box)['orb'], factors(own)['orb'], allowed(other)['orb']),
            (f'{team} TO%', factors(box)['tov'], factors(own)['tov'], allowed(other)['tov']),
        ):
            if None in (game, a, b):
                continue
            measures.append((label, game, a, b) if team == G.away else (label, game, b, a))
    scores = {G.away: [], G.home: []}
    detail = []
    for label, game, away_value, home_value in measures:
        if abs(away_value - home_value) < 1:
            continue
        position = max(0.0, min(1.0, (game - home_value) / (away_value - home_value)))
        scores[G.away].append(position)
        scores[G.home].append(1 - position)
        detail.append(dict(measure=label, game=r1(game), away_season=r1(away_value), home_season=r1(home_value),
                           away_terms=round(position, 2)))
    if len(detail) < 2:
        return
    index = {team: round(mean(scores[team]), 2) for team in G.teams}
    leader = max(G.teams, key=lambda team: index[team])
    M.add('pace.dominance', ['style-dominance'], 'Style dominance index',
          f'Across {len(detail)} measures the game ran {index[G.away]:.2f} on {G.away}\'s terms and {index[G.home]:.2f} on '
          f'{G.home}\'s (1.00 = entirely one team\'s season profile); {leader} set more of the terms',
          dict(index=index, measures=detail), sample=dict(games=min(games.values())),
          salience=scaled(abs(index[G.away] - index[G.home]), .5))


# ------------------------------------------------------------------ runs and droughts

def runs_of(G, threshold=8):
    rows = G.scoring()
    runs, current = [], None
    for index, row in enumerate(rows):
        if current and current['team'] == row['team']:
            current['points'] += row['points']
            current['end'] = index
        else:
            if current and current['points'] >= threshold:
                runs.append(current)
            current = dict(team=row['team'], points=row['points'], start=index, end=index)
    if current and current['points'] >= threshold:
        runs.append(current)
    for run in runs:
        start, end = rows[run['start']], rows[run['end']]
        before = rows[run['start'] - 1]['score'] if run['start'] else {t: 0 for t in G.teams}
        scorers = Counter()
        for row in rows[run['start']:run['end'] + 1]:
            scorers[G.name(row['event']['player'])] += row['points']
        run.update(start_elapsed=rows[run['start'] - 1]['elapsed'] if run['start'] else 0, first_elapsed=start['elapsed'],
                   end_elapsed=end['elapsed'], score_before=before, score_after=end['score'], scorers=dict(scorers),
                   starter=start['event']['player'],
                   stopper=rows[run['end'] + 1]['event']['player'] if run['end'] + 1 < len(rows) else None,
                   stopped_at=rows[run['end'] + 1]['elapsed'] if run['end'] + 1 < len(rows) else None)
    return runs, rows


@computes('runs.runs', 'runs.response', needs=('pbp',))
def runs(G, M):
    found, rows = runs_of(G)
    if not found:
        longest = {team: 0 for team in G.teams}
        for run in runs_of(G, threshold=1)[0]:
            longest[run['team']] = max(longest[run['team']], run['points'])
        M.add('runs.runs', ['runs-none'], 'No runs of 8-0 or more',
              f'Neither team had a run of 8-0 or more; longest runs {G.away} {longest[G.away]}-0, {G.home} {longest[G.home]}-0',
              dict(longest=longest), salience=.5)
    for number, run in enumerate(found, 1):
        team = run['team']
        scorers = ', '.join(f'{name} {pts}' for name, pts in sorted(run['scorers'].items(), key=lambda i: -i[1]))
        text = (f'{team} {run["points"]}-0 run from {G.at(run["first_elapsed"])} to {G.at(run["end_elapsed"])}, '
                f'{run["score_before"][G.away]}-{run["score_before"][G.home]} to {run["score_after"][G.away]}-'
                f'{run["score_after"][G.home]} ({scorers})')
        M.add('runs.runs', ['run', number], f'{team} {run["points"]}-0 run', text,
              dict(team=team, points=run['points'], start=G.at(run['first_elapsed']), end=G.at(run['end_elapsed']),
                   start_elapsed=run['first_elapsed'], end_elapsed=run['end_elapsed'],
                   score_before=run['score_before'], score_after=run['score_after'], scorers=run['scorers']),
              team=team, salience=.4 + scaled(run['points'], 16) * .6)
        other = G.opp(team)
        later = [p for p in G.possessions if p['offense'] == other and p['start'] >= run['end_elapsed']][:5]
        if len(later) == 5:
            points = sum(p['points'] for p in later)
            allowed_back = sum(p['points'] for p in G.possessions if p['offense'] == team and
                               later[0]['start'] <= p['start'] <= later[-1]['end'])
            M.add('runs.response', ['run-response', number], f'{other} response to the {run["points"]}-0 run',
                  f'After {team}\'s {run["points"]}-0 run, {other} scored {points} points on its next 5 possessions '
                  f'while {team} scored {allowed_back}', dict(points=points, possessions=5, opponent_points=allowed_back),
                  team=other, salience=scaled(points - allowed_back, 8))


@computes('runs.droughts', needs=('pbp',))
def droughts(G, M):
    for team in G.teams:
        best = {}
        for name, test in (('field goal', lambda e: e['kind'] == 'shot' and e['made']),
                           ('point', lambda e: e['kind'] in ('shot', 'ft') and e.get('points'))):
            marks = [0] + [e['elapsed'] for e in G.events if e['team'] == team and test(e)] + [G.game_seconds]
            gaps = [(marks[i + 1] - marks[i], marks[i], marks[i + 1]) for i in range(len(marks) - 1)]
            length, start, end = max(gaps)
            opp_points = sum(e['points'] for e in G.events if e['team'] == G.opp(team) and e['kind'] in ('shot', 'ft')
                             and start < e['elapsed'] <= end)
            best[name] = dict(seconds=length, start=G.at(start), end=G.at(end), opponent_points=opp_points)
        fg, pt = best['field goal'], best['point']
        text = (f'{team} longest stretch without a field goal: {fg["seconds"] // 60}:{fg["seconds"] % 60:02d} '
                f'({fg["start"]} to {fg["end"]}, {G.opp(team)} scored {fg["opponent_points"]}); without a point: '
                f'{pt["seconds"] // 60}:{pt["seconds"] % 60:02d} ({pt["start"]} to {pt["end"]})')
        M.add('runs.droughts', ['drought', G.side(team)], f'{team} longest droughts', text, best, team=team,
              salience=scaled(fg['seconds'], 420))


@computes('runs.timeouts', needs=('pbp',))
def timeouts(G, M):
    for number, event in enumerate([e for e in G.events if e['kind'] == 'timeout' and e['team'] in G.final], 1):
        team, t = event['team'], event['elapsed']
        before = [p for p in G.possessions if p['end'] <= t][-6:]
        after = [p for p in G.possessions if p['start'] >= t][:6]
        if len(before) < 3 or len(after) < 3:
            continue

        def pts(rows, side):
            return sum(p['points'] for p in rows if p['offense'] == side)
        b, a = (pts(before, team), pts(before, G.opp(team))), (pts(after, team), pts(after, G.opp(team)))
        M.add('runs.timeouts', ['timeout', number], f'{team} timeout at {G.at(t)}',
              f'{team} timeout at {G.at(t)}: {team} {b[0]}-{b[1]} over the {len(before)} possessions before, '
              f'{a[0]}-{a[1]} over the {len(after)} after',
              dict(before=dict(points=b[0], allowed=b[1], possessions=len(before)),
                   after=dict(points=a[0], allowed=a[1], possessions=len(after))),
              team=team, sample=dict(possessions=min(len(before), len(after))),
              salience=scaled((a[0] - a[1]) - (b[0] - b[1]), 12))


def win_probability(G):
    """ESPN win probability per play, for the canonical home/away teams."""
    rows = (G.payload or {}).get('winprobability')
    homeaway = (G.parsed or {}).get('homeaway') or {}
    espn_home = next((team for team, side in homeaway.items() if side == 'home'), None)
    if not isinstance(rows, list) or not espn_home:
        return []
    by_id = {e['id']: e for e in G.events}
    found = []
    for row in rows:
        event = by_id.get(str(row.get('playId')))
        value = num(row.get('homeWinPercentage'))
        if event and value is not None:
            found.append(dict(event=event, home=espn_home, prob={espn_home: value, G.opp(espn_home): 1 - value}))
    return found


def _cause(G, event):
    """The play behind a probability change: the latest scoring play,
    turnover, foul, rebound or shot at or before ``event``."""
    for index in range(event['index'], -1, -1):
        candidate = G.events[index]
        if candidate['kind'] in ('shot', 'ft', 'turnover', 'foul', 'rebound', 'steal', 'block'):
            return candidate
    return event


@computes('runs.wp_swings', needs=('pbp', 'espn'))
def wp_swings(G, M):
    rows = win_probability(G)
    swings = []
    for previous, row in zip(rows, rows[1:]):
        delta = row['prob'][G.away] - previous['prob'][G.away]
        swings.append((abs(delta), delta, row))
    for number, (size, delta, row) in enumerate(sorted(swings, key=lambda s: -s[0])[:3], 1):
        if size < .05:
            break
        gainer = G.away if delta > 0 else G.home
        event = _cause(G, row['event'])
        M.add('runs.wp_swings', ['wp-swing', number], 'Win-probability swing',
              f'{event["text"]} at {G.at(event["elapsed"])} moved {gainer}\'s ESPN win probability by '
              f'{100 * size:.1f} points to {100 * row["prob"][gainer]:.1f}%',
              dict(play=event['text'], at=G.at(event['elapsed']), team=gainer, swing=r1(100 * size),
                   after=r1(100 * row['prob'][gainer])), team=gainer, salience=scaled(size, .3))


# ------------------------------------------------------------------ down the stretch

def score_at(G, elapsed):
    score = {team: 0 for team in G.teams}
    for row in G.scoring():
        if row['elapsed'] > elapsed:
            break
        score = row['score']
    return dict(score)


@computes('late.entering', 'late.team', needs=('pbp',))
def late_game(G, M):
    end = G.game_seconds
    parts, value = [], {}
    for minutes in (5, 2):
        mark = REGULATION - 60 * minutes
        entering = score_at(G, mark)
        final = G.final
        scored = {t: final[t] - entering[t] for t in G.teams}
        parts.append(f'entering the final {minutes} minutes of regulation {G.away} {entering[G.away]}, {G.home} '
                     f'{entering[G.home]}; from there {G.away} scored {scored[G.away]}, {G.home} {scored[G.home]}')
        value[f'final_{minutes}'] = dict(entering=entering, scored=scored)
    text = '; '.join(parts) + (' (including overtime)' if end > REGULATION else '')
    M.add('late.entering', ['late-score'], 'Score entering the final minutes', text[0].upper() + text[1:], value,
          salience=.9 if G.margin <= 10 else .5)
    for team in G.teams:
        late = [e for e in G.events if G.late(e) and e['team'] == team]
        fg = [e for e in late if e['kind'] == 'shot']
        ft = [e for e in late if e['kind'] == 'ft']
        tov = sum(1 for e in late if e['kind'] == 'turnover')
        points = sum(e.get('points', 0) for e in late if e['kind'] in ('shot', 'ft'))
        fgm, ftm = sum(e['made'] for e in fg), sum(e['made'] for e in ft)
        M.add('late.team', ['late-line', G.side(team)], f'{team} final five minutes',
              f'{team} in the final 5 minutes{" and overtime" if end > REGULATION else ""}: {points} points, FG '
              f'{pct_text(fgm, len(fg))}, FT {pct_text(ftm, len(ft))}, {tov} turnovers',
              dict(points=points, fgm=fgm, fga=len(fg), ftm=ftm, fta=len(ft), turnovers=tov), team=team,
              salience=.8 if G.margin <= 10 else .35)


@computes('late.players', needs=('pbp',))
def late_players(G, M):
    for team in G.teams:
        lines = defaultdict(lambda: dict(points=0, fgm=0, fga=0, ftm=0, fta=0, tov=0))
        for e in G.events:
            if not G.late(e) or e['team'] != team or not e.get('player'):
                continue
            line = lines[e['player']]
            if e['kind'] == 'shot':
                line['fga'] += 1
                line['fgm'] += int(e['made'])
                line['points'] += e['points']
            elif e['kind'] == 'ft':
                line['fta'] += 1
                line['ftm'] += int(e['made'])
                line['points'] += e['points']
            elif e['kind'] == 'turnover':
                line['tov'] += 1
        shots = sum(line['fga'] for line in lines.values())
        ranked = sorted(lines.items(), key=lambda item: (-item[1]['points'], -item[1]['fga']))
        parts = [f'{G.name(pid)} {line["points"]} pts ({line["fgm"]}-{line["fga"]} FG, {line["ftm"]}-{line["fta"]} FT, '
                 f'{line["tov"]} TO)' for pid, line in ranked if any(line.values())]
        if not parts:
            continue
        top = max(lines.items(), key=lambda item: item[1]['fga'])
        text = f'{team} late lines: ' + '; '.join(parts[:5])
        if shots:
            text += f'; {G.name(top[0])} took {top[1]["fga"]} of {shots} late shots'
        M.add('late.players', ['late-players', G.side(team)], f'{team} late-game players', text,
              {G.name(pid): line for pid, line in lines.items()}, team=team, salience=.7 if G.margin <= 8 else .3)


@computes('late.ft_vs_season', needs=('pbp', 'history'))
def late_ft(G, M):
    for team in G.teams:
        ft = [e for e in G.events if G.late(e) and e['team'] == team and e['kind'] == 'ft' and not e.get('technical')]
        totals = season_totals(G.season_rows(team))
        season = ratio(totals.get('team_ftm'), totals.get('team_fta'))
        if not ft or season is None:
            continue
        made = sum(e['made'] for e in ft)
        game = 100 * made / len(ft)
        M.add('late.ft_vs_season', ['late-ft', G.side(team)], f'{team} late free throws',
              f'{team} late free throws {pct_text(made, len(ft))} vs {season:.1f}% season',
              dict(made=made, attempts=len(ft), pct=r1(game), season=r1(season)), team=team,
              sample=dict(attempts=len(ft)), compare=dict(season=r1(season)), salience=scaled(game - season, 30))


@computes('late.close_record', needs=('history',))
def close_record(G, M):
    for team in G.teams:
        close = [r for r in G.season_rows(team) if abs((num(r.get('team_pts')) or 0) - (num(r.get('opponent_pts')) or 0)) <= 5]
        wins = sum(1 for r in close if num(r['team_pts']) > num(r['opponent_pts']))
        M.add('late.close_record', ['close-record', G.side(team)], f'{team} close games coming in',
              f'{team} was {wins}-{len(close) - wins} in games decided by 5 or fewer before this one',
              dict(wins=wins, losses=len(close) - wins), team=team, sample=dict(games=len(close)),
              salience=.5 if G.margin <= 5 else .2)


@computes('late.wp_at_5', needs=('pbp', 'espn'))
def wp_at_5(G, M):
    rows = [row for row in win_probability(G) if row['event']['elapsed'] <= REGULATION - LATE_SECONDS]
    if not rows:
        return
    row = rows[-1]
    M.add('late.wp_at_5', ['wp-at-5'], 'ESPN win probability with 5 minutes left',
          f'With 5:00 left in regulation ESPN gave {G.away} {100 * row["prob"][G.away]:.1f}% and {G.home} '
          f'{100 * row["prob"][G.home]:.1f}%', {t: r1(100 * row['prob'][t]) for t in G.teams},
          salience=scaled(1 - row['prob'][G.winner], .6))


# ------------------------------------------------------------------ balance

def played(rows):
    return [r for r in rows if (num(r.get('mp')) or 0) > 0]


@computes('balance.shares', 'balance.bench', 'balance.gini', needs=('box',))
def balance(G, M):
    for team in G.teams:
        rows = played(G.box.get(team, []))
        points = sorted((num(r.get('pts')) or 0 for r in rows), reverse=True)
        total = sum(points)
        if not total:
            continue
        doubles = sum(1 for p in points if p >= 10)
        M.add('balance.shares', ['scoring-shares', G.side(team)], f'{team} scoring balance',
              f'{team}: top scorer {100 * points[0] / total:.1f}% of points, top three {100 * sum(points[:3]) / total:.1f}%, '
              f'{doubles} double-figure scorers',
              dict(top_share=r1(100 * points[0] / total), top3_share=r1(100 * sum(points[:3]) / total), double_figures=doubles),
              team=team, salience=scaled(100 * points[0] / total - 25, 20))
        bench = [r for r in rows if str(r.get('role') or '').lower() != 'starter']
        bench_pts, bench_min = sum(num(r.get('pts')) or 0 for r in bench), sum(num(r.get('mp')) or 0 for r in bench)
        history = G.player_history_games(team)
        season_bench = mean([sum(num(r.get('pts')) or 0 for r in g if str(r.get('role') or '').lower() != 'starter')
                             for g in history])
        text = f'{team} bench: {bench_pts:.0f} points in {bench_min:.0f} minutes'
        if season_bench is not None:
            text += f' vs {season_bench:.1f} bench points per game over {len(history)} earlier games'
        M.add('balance.bench', ['bench', G.side(team)], f'{team} bench production', text,
              dict(points=bench_pts, minutes=bench_min, season_points=r1(season_bench)), team=team,
              sample=dict(games=len(history)), compare=dict(season_points=r1(season_bench)),
              salience=scaled(bench_pts - (season_bench if season_bench is not None else bench_pts), 15))
        g = gini(points)
        season_g = mean([gini([num(r.get('pts')) or 0 for r in played(game)]) for game in history])
        if g is not None:
            text = f'{team} scoring Gini {g:.2f} (0 = even, 1 = one scorer)'
            if season_g is not None:
                text += f' vs {season_g:.2f} season average'
            M.add('balance.gini', ['gini', G.side(team)], f'{team} scoring concentration', text,
                  dict(gini=round(g, 2), season=round(season_g, 2) if season_g is not None else None), team=team,
                  sample=dict(games=len(history)), salience=scaled(g - (season_g if season_g is not None else g), .15))


@computes('balance.assist_network', needs=('pbp',))
def assist_network(G, M):
    for team in G.teams:
        pairs = Counter()
        points = Counter()
        for e in G.events:
            if e['kind'] == 'shot' and e['team'] == team and e['made'] and e.get('assist'):
                pairs[(e['assist'], e['player'])] += 1
                points[(e['assist'], e['player'])] += e['points']
        if not pairs:
            continue
        top = pairs.most_common(4)
        M.add('balance.assist_network', ['assist-network', G.side(team)], f'{team} assist network',
              f'{team} top connections: ' + '; '.join(f'{G.name(a)} to {G.name(b)} {plural(n, "time")} ({points[(a, b)]} points)'
                                                    for (a, b), n in top),
              [dict(passer=G.name(a), scorer=G.name(b), assists=n, points=points[(a, b)]) for (a, b), n in top],
              team=team, salience=scaled(top[0][1], 6))


# ------------------------------------------------------------------ possession battles

@computes('poss.turnovers', needs=('pbp',))
def turnovers(G, M):
    for team in G.teams:
        tos = [e for e in G.events if e['kind'] == 'turnover' and e['team'] == team]
        live = sum(1 for e in tos if e.get('live'))
        off = _points_off_turnovers(G, team)
        M.add('poss.turnovers', ['turnovers', G.side(team)], f'{team} turnovers',
              f'{team}: {len(tos)} turnovers ({live} live-ball steals, {len(tos) - live} dead-ball); {G.opp(team)} '
              f'scored {off} points off them', dict(turnovers=len(tos), live=live, dead=len(tos) - live, points_off=off),
              team=team, salience=scaled(off, 20))


def _points_off_turnovers(G, team):
    """Opponent points on the possession right after a ``team`` turnover."""
    total = 0
    for index, possession in enumerate(G.possessions):
        if possession['offense'] == team and possession['end_kind'] in ('live_turnover', 'dead_turnover'):
            nxt = G.possessions[index + 1] if index + 1 < len(G.possessions) else None
            if nxt and nxt['offense'] == G.opp(team):
                total += nxt['points']
    return total


@computes('poss.rebounds', needs=('box',))
def rebounds(G, M):
    for team in G.teams:
        box, opp = G.team_box[team], G.team_box[G.opp(team)]
        orb, drb, opp_orb = num(box.get('team_orb')), num(box.get('team_drb')), num(opp.get('team_orb'))
        dreb_pct = ratio(drb, (drb or 0) + (opp_orb or 0)) if drb is not None and opp_orb is not None else None
        second = sum(p['second_chance_points'] for p in G.possessions if p['offense'] == team) if G.has_pbp else None
        parts = [f'{orb:.0f} offensive rebounds' if orb is not None else None,
                 f'{second} second-chance points' if second is not None else None]
        if not any(parts) and dreb_pct is None:
            continue  # The box score has no rebounding split for this team.
        text = f'{team}: ' + ', '.join(part for part in parts if part) + \
            (f'{"; " if any(parts) else ""}defensive rebound rate {dreb_pct:.1f}%' if dreb_pct is not None else '')
        M.add('poss.rebounds', ['rebounding', G.side(team)], f'{team} rebounding battle', text,
              dict(offensive_rebounds=orb, second_chance_points=second, defensive_rebound_pct=r1(dreb_pct)),
              team=team, salience=scaled((second or 0), 18))


@computes('poss.fouls', needs=('pbp',))
def fouls(G, M):
    for team in G.teams:
        opp = G.opp(team)
        committed = [e for e in G.events if e['kind'] == 'foul' and e['team'] == team]
        drawn = [e for e in G.events if e['kind'] == 'foul' and e['team'] == opp]
        parts, value = [], dict(committed=len(committed), drawn=len(drawn), bonus={})
        for period, label in ((1, 'first half'), (2, 'second half')):
            half = [e for e in committed if e['period'] == period and not e.get('technical')]
            if len(half) >= 7:
                reached = half[6]
                fts = [e for e in G.events if e['kind'] == 'ft' and e['team'] == opp and e['period'] == period
                       and e['elapsed'] >= reached['elapsed'] and not e.get('technical')]
                made = sum(e['made'] for e in fts)
                parts.append(f'put {opp} in the bonus at {G.at(reached["elapsed"])} of the {label}, after which {opp} '
                             f'made {made} of {len(fts)} free throws')
                value['bonus'][label] = dict(at=G.at(reached['elapsed']), ft_made=made, ft_attempts=len(fts))
        text = f'{team} committed {len(committed)} fouls and drew {len(drawn)}' + ('; ' + '; '.join(parts) if parts else '')
        M.add('poss.fouls', ['fouls', G.side(team)], f'{team} fouls and the bonus', text, value, team=team,
              salience=scaled(len(committed) - len(drawn), 10))


@computes('poss.defense', needs=('pbp',))
def defense_plays(G, M):
    for team in G.teams:
        rows = defaultdict(Counter)
        for e in G.events:
            if e['team'] != team:
                continue
            if e['kind'] == 'ft' and e.get('and_one') and e.get('player'):
                rows[e['player']]['and-one'] += 1
            elif e['kind'] == 'block' and e.get('player'):
                rows[e['player']]['block'] += 1
            elif e['kind'] == 'steal' and e.get('player'):
                rows[e['player']]['steal'] += 1
        if not rows:
            continue
        ordered = sorted(rows.items(), key=lambda item: -sum(item[1].values()))
        M.add('poss.defense', ['and-ones-blocks-steals', G.side(team)], f'{team} and-ones, blocks and steals',
              f'{team}: ' + '; '.join(f'{G.name(pid)} ' + ', '.join(plural(n, k) for k, n in counts.items())
                                    for pid, counts in ordered[:6]),
              {G.name(pid): dict(counts) for pid, counts in ordered}, team=team,
              salience=scaled(max(sum(c.values()) for c in rows.values()), 6))


# ------------------------------------------------------------------ helpers

def _period_points(G, team, period):
    return sum(e['points'] for e in G.events if e['team'] == team and e['kind'] in ('shot', 'ft') and e['period'] == period)


__all__ = ['season_totals', 'factors', 'game_type', 'runs_of', 'score_at', 'win_probability', 'game_pace', 'played',
           'period_start']
