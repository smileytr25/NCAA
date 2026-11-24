"""Player metrics: each player's line against his own season to date."""
from collections import defaultdict

from utility.analytics.common import computes, f1, mean, num, r1, ratio, scaled, signed
from utility.analytics.pbp import period_length, period_start

LINE_STATS = (('pts', 'points'), ('gmsc', 'Game Score'), ('usg_pct', 'usage'), ('ortg', 'ORtg'), ('drtg', 'DRtg'),
              ('bpm', 'BPM'))
HIGH_STATS = (('pts', 'points'), ('trb', 'rebounds'), ('ast', 'assists'), ('stl', 'steals'), ('blk', 'blocks'),
              ('fg3m', 'made threes'), ('gmsc', 'Game Score'))


def efg(row):
    fgm, fg3m, fga = num(row.get('fgm')), num(row.get('fg3m')), num(row.get('fga'))
    return ratio(fgm + .5 * fg3m, fga) if None not in (fgm, fg3m) else None


def ts(row):
    pts, fga, fta = num(row.get('pts')), num(row.get('fga')), num(row.get('fta'))
    return ratio(pts, 2 * (fga + .475 * fta)) if None not in (pts, fga, fta) and (fga + fta) else None


def minutes(row):
    return num(row.get('mp')) or 0


def season_rows(G, team, player):
    return [r for r in G.player_history.get(team, {}).get(player, []) if minutes(r) > 0]


def season_mean(rows, key):
    return mean([num(r.get(key)) for r in rows])


def _players(G, team):
    return sorted((r for r in G.box.get(team, []) if minutes(r) > 0), key=lambda r: (-(num(r.get('gmsc')) or 0), r['player']))


@computes('players.line', 'players.swings', 'players.role', 'players.turnovers_usage', 'players.highs', needs=('box',))
def lines(G, M):
    for team in G.teams:
        side = G.side(team)
        swings = []
        for row in _players(G, team):
            name = row['player']
            season = season_rows(G, team, name)
            mp = minutes(row)
            parts = [f'{name}: {num(row.get("pts")) or 0:.0f} points in {mp:.0f} minutes']
            for label, value in (('eFG', efg(row)), ('TS', ts(row))):
                if value is not None and (num(row.get('fga')) or 0) + (num(row.get('fta')) or 0):
                    parts.append(f'{label} {value:.1f}%')
            for key, label in LINE_STATS[1:]:
                if num(row.get(key)) is not None:
                    value = num(row[key])
                    parts.append(f'{label} {value:.1f}' + ('%' if key == 'usg_pct' else ''))
            compare = {}
            if season:
                averages = {key: season_mean(season, key) for key, _ in LINE_STATS}
                bits = [f'{label} {averages[key]:.1f}' for key, label in (('pts', 'points'), ('gmsc', 'Game Score'))
                        if averages[key] is not None]
                if bits:
                    parts.append(f'season averages over {len(season)} earlier games: ' + ', '.join(bits))
                compare = {key: r1(value) for key, value in averages.items()}
            gs, gs_season = num(row.get('gmsc')), compare.get('gmsc')
            diff = gs - gs_season if gs is not None and gs_season is not None else None
            if diff is not None:
                swings.append((diff, name, gs, gs_season, len(season)))
            M.add('players.line', ['player', side, name], f'{name} game line', '; '.join(parts),
                  dict(points=num(row.get('pts')), minutes=mp, efg=r1(efg(row)), ts=r1(ts(row)),
                       usage=num(row.get('usg_pct')), ortg=num(row.get('ortg')), drtg=num(row.get('drtg')),
                       bpm=num(row.get('bpm')), game_score=gs, starter=str(row.get('role') or '').lower() == 'starter'),
                  team=team, player=name, sample=dict(minutes=mp, games=len(season)), compare=compare,
                  salience=max(scaled(gs, 25) * .8, scaled(diff, 12)))
            _role(G, M, team, row, season)
            _turnovers(G, M, team, row)
            _highs(G, M, team, row, season)
        swings.sort(reverse=True)
        picked = [s for s in swings[:2] if s[0] > 0] + [s for s in swings[::-1][:2] if s[0] < 0]
        for diff, name, gs, avg, games in picked:
            word = 'above' if diff > 0 else 'below'
            M.add('players.swings', ['swing', side, name], f'{name} Game Score swing',
                  f'{name} Game Score {gs:.1f}, {abs(diff):.1f} {word} his {avg:.1f} average over {games} earlier games',
                  dict(game_score=gs, season=avg, diff=r1(diff)), team=team, player=name, sample=dict(games=games),
                  compare=dict(season=avg), salience=scaled(diff, 12))


def _role(G, M, team, row, season):
    if not season:
        return
    name, mp = row['player'], minutes(row)
    avg_min = season_mean(season, 'mp')
    starts = sum(1 for r in season if str(r.get('role') or '').lower() == 'starter')
    started = str(row.get('role') or '').lower() == 'starter'
    usual_starter = starts * 2 > len(season)
    rate = (num(row.get('pts')) or 0) / mp if mp else None
    season_rate = mean([(num(r.get('pts')) or 0) / minutes(r) for r in season if minutes(r)])
    changed = started != usual_starter or (avg_min is not None and abs(mp - avg_min) >= 10)
    text = (f'{name}: {mp:.0f} minutes vs {avg_min:.1f} average, {rate:.2f} points per minute vs {season_rate:.2f}; '
            f'{"started" if started else "came off the bench"} after starting {starts} of {len(season)} earlier games')
    if changed:
        text += '; role change'
    M.add('players.role', ['role', G.side(team), name], f'{name} role', text,
          dict(minutes=mp, season_minutes=r1(avg_min), points_per_minute=round(rate, 2) if rate is not None else None,
               season_points_per_minute=round(season_rate, 2) if season_rate is not None else None, started=started,
               season_starts=starts, role_change=changed),
          team=team, player=name, sample=dict(games=len(season)), compare=dict(minutes=r1(avg_min)),
          salience=.6 if changed else scaled(mp - (avg_min or mp), 15) * .5)


def _turnovers(G, M, team, row):
    tov = num(row.get('tov')) or 0
    if tov < 2:
        return
    name = row['player']
    usage, tov_pct = num(row.get('usg_pct')), num(row.get('tov_pct'))
    text = f'{name}: {tov:.0f} turnovers' + (f' on {usage:.1f}% usage' if usage is not None else '') + \
        (f' (turnover rate {tov_pct:.1f}%)' if tov_pct is not None else '')
    M.add('players.turnovers_usage', ['turnovers-usage', G.side(team), name], f'{name} turnovers against usage', text,
          dict(turnovers=tov, usage=usage, tov_pct=tov_pct), team=team, player=name, sample=dict(minutes=minutes(row)),
          salience=scaled((tov_pct or 0) - 15, 25))


def _highs(G, M, team, row, season):
    if len(season) < 2:
        return
    name = row['player']
    highs = []
    for key, label in HIGH_STATS:
        value = num(row.get(key))
        previous = [num(r.get(key)) for r in season if num(r.get(key)) is not None]
        if value is not None and previous and value > max(previous) and value > 0:
            highs.append((label, value, max(previous)))
    if highs:
        M.add('players.highs', ['season-high', G.side(team), name], f'{name} season highs',
              f'{name} season highs in ' + ', '.join(f'{label} ({value:g}, previous high {old:g})' for label, value, old in highs)
              + f' across {len(season) + 1} games', [dict(stat=label, value=value, previous=old) for label, value, old in highs],
              team=team, player=name, sample=dict(games=len(season)), salience=.4 + .15 * len(highs))


# ------------------------------------------------------------------ foul trouble

def personal_fouls(G, team):
    """Player id -> list of foul events (technicals excluded)."""
    fouls = defaultdict(list)
    for e in G.events:
        if e['kind'] == 'foul' and e['team'] == team and e.get('player') and not e.get('technical'):
            fouls[e['player']].append(e)
    return fouls


def trouble_spells(G, team):
    """Each foul-trouble moment (2 fouls in the first half, 4 total) with
    the seconds the player then sat before returning or the period ending."""
    spells = []
    for pid, fouls in personal_fouls(G, team).items():
        first_half = [f for f in fouls if f['period'] == 1]
        marks = []
        if len(first_half) >= 2:
            marks.append(('2 fouls in the first half', first_half[1]))
        if len(fouls) >= 4:
            marks.append(('4 fouls', fouls[3]))
        for label, foul in marks:
            end = period_start(foul['period']) + period_length(foul['period'])
            if label == '4 fouls':
                end = G.game_seconds
            sat, net = 0, 0
            resting = False
            for stint in G.stints:
                if stint['end'] <= foul['elapsed'] or stint['start'] >= end:
                    continue
                if pid in stint['lineup'][team]:
                    if resting or stint['start'] > foul['elapsed']:
                        break
                    continue
                resting = True
                sat += stint['seconds']
                net += stint['points'][team] - stint['points'][G.opp(team)]
            spells.append(dict(player=pid, label=label, at=G.at(foul['elapsed']), seconds_sat=sat, net_while_sat=net,
                               fouls=len(fouls)))
    return spells


@computes('players.foul_trouble', needs=('pbp', 'lineups'))
def foul_trouble(G, M):
    for team in G.teams:
        for spell in trouble_spells(G, team):
            name = G.name(spell['player'])
            sat = spell['seconds_sat']
            text = (f'{name} picked up {spell["label"]} at {spell["at"]} and ' +
                    (f'sat {sat // 60}:{sat % 60:02d} before returning or the period ending' if sat else 'stayed on the floor') +
                    f'; finished with {spell["fouls"]} fouls')
            M.add('players.foul_trouble', ['foul-trouble', G.side(team), name, spell['label']], f'{name} foul trouble',
                  text, dict(spell, player=name, minutes_lost=round(spell['seconds_sat'] / 60, 1)), team=team, player=name,
                  salience=scaled(spell['seconds_sat'], 600))


__all__ = ['efg', 'ts', 'minutes', 'season_rows', 'trouble_spells', 'signed', 'f1']
