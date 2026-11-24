"""Context metrics: forecast against result, résumé and the March lens.

Season rows are strictly before the assessed game. Opponent tiers use the
KenPom snapshot dated before this game, not the snapshot from each earlier
game's date.
"""
from datetime import date as Date

from utility.analytics.common import computes, mean, num, r1, ratio, scaled, stdev
from utility.analytics.team import factors, game_pace, season_totals

MEASURES = (('efg', 'eFG%'), ('tov', 'TO%'), ('orb', 'OREB%'), ('ftr', 'FT rate'))
SD_FLOOR = {'ortg': 6.0, 'drtg': 6.0}  # Per 100 possessions; percentages use 3 points.


def _day(value):
    return Date.fromisoformat(str(value)[:10])


def _won(row):
    return (num(row.get('team_pts')) or 0) > (num(row.get('opponent_pts')) or 0)


def tier(rank):
    if rank is None:
        return 'unrated'
    return 'top 25' if rank <= 25 else 'top 50' if rank <= 50 else 'top 100' if rank <= 100 else \
        'top 200' if rank <= 200 else 'outside the top 200'


# ------------------------------------------------------------------ forecast

@computes('forecast.ours', needs=('prediction',))
def ours(G, M):
    section = G.prediction or {}
    comparison = section.get('comparison') or {}
    teams = comparison.get('teams') or {}
    if set(teams) != set(G.teams):
        return
    provenance = section.get('provenance')
    label = 'forecast'  # Reports don't discuss where the forecast came from.
    parts = []
    for team in G.teams:
        row = teams[team]
        parts.append(f'{team} median {row["median"]}, scored {int(row["actual"])} ({row["residual"]:+.1f}, '
                     f'{"inside" if row.get("inside80") else "outside"} the 80% range)')
    probability = comparison.get('win_probability') or {}
    text = f'Our {label}: ' + '; '.join(parts)
    if probability:
        text += f'; win probability {G.winner} {100 * probability[G.winner]:.1f}% for the eventual winner'
    M.add('forecast.ours', ['our-forecast'], 'Our forecast against the result', text,
          dict(provenance=provenance, teams={t: dict(median=teams[t]['median'], actual=teams[t]['actual'],
                                                    residual=teams[t]['residual'], inside80=teams[t].get('inside80'))
                                             for t in G.teams},
               winner_probability=r1(100 * probability[G.winner]) if probability else None),
          salience=scaled(1 - (probability.get(G.winner) or .5), .6) if probability else .5)


def espn_line(G):
    """First ESPN pickcenter line, as canonical-team numbers."""
    lines = (G.payload or {}).get('pickcenter')
    homeaway = (G.parsed or {}).get('homeaway') or {}
    home = next((team for team, side in homeaway.items() if side == 'home'), None)
    if not isinstance(lines, list) or not lines or not home:
        return None
    line = lines[0]
    spread, total = num(line.get('spread')), num(line.get('overUnder'))
    if spread is None and total is None:
        return None
    provider = ((line.get('provider') or {}).get('name')) or 'ESPN'
    return dict(provider=provider, home=home, away=G.opp(home), spread=spread, total=total,
                home_moneyline=num((line.get('homeTeamOdds') or {}).get('moneyLine')),
                away_moneyline=num((line.get('awayTeamOdds') or {}).get('moneyLine')))


@computes('forecast.espn', 'forecast.compare', needs=('espn',))
def market(G, M):
    line = espn_line(G)
    if not line:
        return
    home, away = line['home'], line['away']
    actual_margin = G.final[home] - G.final[away]
    actual_total = G.final[home] + G.final[away]
    parts, value = [f'{line["provider"]} line listed by ESPN'], dict(provider=line['provider'])
    if line['spread'] is not None:
        favorite = home if line['spread'] < 0 else away
        size = abs(line['spread'])
        cover = actual_margin + line['spread']
        favorite_margin = G.final[favorite] - G.final[G.opp(favorite)]
        parts.append(f'{favorite} -{size:g}; {favorite} {"won by " + str(favorite_margin) if favorite_margin > 0 else "lost by " + str(-favorite_margin)}'
                     f', {"covering" if (cover > 0 and favorite == home) or (cover < 0 and favorite == away) else "not covering"}')
        value.update(favorite=favorite, spread=size, favorite_margin=favorite_margin)
    if line['total'] is not None:
        parts.append(f'total {line["total"]:g}, actual {actual_total} ({"over" if actual_total > line["total"] else "under" if actual_total < line["total"] else "push"} by {abs(actual_total - line["total"]):g})')
        value.update(total=line['total'], actual_total=actual_total)
    text = '; '.join(parts)
    M.add('forecast.espn', ['espn-line'], 'ESPN-listed line against the result', text, value,
          salience=scaled(abs(actual_margin + (line['spread'] or 0)), 20))
    section = (G.prediction or {}).get('comparison') or {}
    teams = section.get('teams') or {}
    if line['spread'] is None or line['total'] is None or set(teams) != set(G.teams):
        return
    ours_margin = teams[home]['median'] - teams[away]['median']
    market_margin = -line['spread']
    implied = {home: (line['total'] + market_margin) / 2, away: (line['total'] - market_margin) / 2}
    ours_error, market_error = abs(ours_margin - actual_margin), abs(market_margin - actual_margin)
    closer = 'our forecast' if ours_error < market_error else 'the line' if market_error < ours_error else 'neither'
    team_errors = {t: dict(ours=round(abs(teams[t]['median'] - G.final[t]), 1), line=round(abs(implied[t] - G.final[t]), 1))
                   for t in G.teams}
    worst = max(G.teams, key=lambda t: max(team_errors[t].values()))
    M.add('forecast.compare', ['forecast-vs-line'], 'Our forecast against the line',
          f'Margin miss: our forecast {ours_error:.1f} points, the line {market_error:.1f}; {closer} was closer. '
          f'Biggest team miss on {worst}: ours {team_errors[worst]["ours"]}, line-implied {team_errors[worst]["line"]}',
          dict(ours_margin_error=round(ours_error, 1), line_margin_error=round(market_error, 1), closer=closer,
               team_errors=team_errors), salience=scaled(ours_error - market_error, 10) * .6)


# ------------------------------------------------------------------ résumé

def _venue(G, team):
    if G.neutral:
        return 'neutral'
    return 'home' if team == G.home else 'road'


@computes('resume.opponent', needs=('box',))
def opponent(G, M):
    for team in G.teams:
        opp = G.opp(team)
        rank = (G.kenpom.get(opp) or {}).get('kenpom_rank')
        result = 'win' if team == G.winner else 'loss'
        text = (f'{team}: {_venue(G, team)} {result} against {opp} ({"KenPom #" + str(rank) if rank else "no KenPom rank"}, '
                f'{tier(rank)}); Quadrants wait for the NET')
        M.add('resume.opponent', ['opponent', G.side(team)], f'{team} result value', text,
              dict(venue=_venue(G, team), result=result, opponent_rank=rank, tier=tier(rank)), team=team,
              salience=.7 if (result == 'win' and rank and rank <= 50) or (result == 'loss' and rank and rank > 150) else .3)


@computes('resume.rest', 'resume.form', 'resume.tiers', needs=('history',))
def schedule(G, M):
    today = _day(G.date)
    for team in G.teams:
        side = G.side(team)
        rows = sorted(G.season_rows(team), key=lambda r: str(r.get('date')))
        if not rows:
            M.add('resume.rest', ['rest', side], f'{team} rest', f'{team} was playing its first game of the season',
                  dict(first_game=True), team=team, salience=.3)
            continue
        last = _day(rows[-1]['date'])
        rest = (today - last).days
        dense = sum(1 for r in rows if (today - _day(r['date'])).days <= 4) + 1 >= 3
        text = f'{team} played {rest} day{"s" if rest != 1 else ""} after its previous game'
        if rest == 1:
            text += ' (back-to-back)'
        if dense:
            text += '; third game in five days'
        M.add('resume.rest', ['rest', side], f'{team} rest', text, dict(days=rest, back_to_back=rest == 1, three_in_five=dense),
              team=team, salience=.5 if rest <= 1 or dense else .15)
        results = ['W' if _won(r) else 'L' for r in rows]
        streak_kind, streak = results[-1], 0
        for item in reversed(results):
            if item != streak_kind:
                break
            streak += 1
        last5 = results[-5:]
        M.add('resume.form', ['form', side], f'{team} form coming in',
              f'{team} came in {results.count("W")}-{results.count("L")} on a {streak}-game {"winning" if streak_kind == "W" else "losing"} '
              f'streak, {last5.count("W")}-{last5.count("L")} in its last {len(last5)}',
              dict(record=[results.count('W'), results.count('L')], streak=f'{streak_kind}{streak}',
                   last5=[last5.count('W'), last5.count('L')]), team=team, salience=scaled(streak, 6) * .4)
        tiers = {}
        for name, limit in (('top 50', 50), ('top 100', 100)):
            games = [r for r in rows if ((G.kenpom.get(r.get('opponent')) or {}).get('kenpom_rank') or 999) <= limit]
            tiers[name] = [sum(1 for r in games if _won(r)), sum(1 for r in games if not _won(r))]
        road = [r for r in rows if str(r.get('location') or '').lower() in ('away', 'road', 'neutral')]
        tiers['away or neutral'] = [sum(1 for r in road if _won(r)), sum(1 for r in road if not _won(r))]
        M.add('resume.tiers', ['tiers', side], f'{team} record by tier',
              f'{team} before this game: ' + '; '.join(f'{w}-{lost} against the {k}' if k.startswith('top') else f'{w}-{lost} {k}'
                                                       for k, (w, lost) in tiers.items())
              + ' (opponent ranks from the KenPom snapshot before this game; season rows do not mark neutral sites)',
              tiers, team=team, sample=dict(games=len(rows)), salience=.3)


@computes('resume.season_rank', 'march.pattern', needs=('box', 'history'))
def season_rank(G, M):
    for team in G.teams:
        rows = G.season_rows(team)
        if not rows:
            continue
        game = _profile(G.team_box[team], G)
        season = [_profile(r) for r in rows]
        notes = []
        for key, label, better in (('efg', 'eFG%', 1), ('tov', 'TO%', -1), ('orb', 'OREB%', 1), ('ortg', 'offensive efficiency', 1),
                                   ('drtg', 'defensive efficiency', -1)):
            values = [s[key] for s in season if s[key] is not None]
            if game[key] is None or not values:
                continue
            if all((game[key] - v) * better > 0 for v in values):
                notes.append(f'best {label} of the season ({game[key]:.1f})')
            elif all((game[key] - v) * better < 0 for v in values):
                notes.append(f'worst {label} of the season ({game[key]:.1f})')
        if notes:
            M.add('resume.season_rank', ['season-rank', G.side(team)], f'{team} season ranks',
                  f'{team} across {len(rows) + 1} games: ' + '; '.join(notes), dict(notes=notes), team=team,
                  sample=dict(games=len(rows)), salience=.4 + .1 * len(notes))
        broke = []
        for key, label in (('efg', 'eFG%'), ('tov', 'TO%'), ('orb', 'OREB%'), ('ftr', 'FT rate'), ('three_rate', '3PA rate'),
                           ('ortg', 'offensive efficiency'), ('drtg', 'defensive efficiency')):
            values = [s[key] for s in season if s[key] is not None]
            sd = stdev(values)
            if game[key] is None or sd is None:
                continue
            sd = max(sd, SD_FLOOR.get(key, 3.0))  # A few similar games must not make every change "extreme".
            z = (game[key] - mean(values)) / sd
            if abs(z) >= 1:
                broke.append((label, game[key], mean(values), z))
        if len(rows) >= 3:
            verdict = 'fit its season pattern' if not broke else f'broke its season pattern on {len(broke)} of 7 measures'
            M.add('march.pattern', ['pattern', G.side(team)], f'{team} against its season pattern',
                  f'{team} {verdict}' + (': ' + '; '.join(f'{label} {g:.1f} vs {m:.1f} average ({z:+.1f} SD)'
                                                         for label, g, m, z in broke) if broke else ''),
                  [dict(measure=label, game=r1(g), season=r1(m), z=r1(z)) for label, g, m, z in broke], team=team,
                  sample=dict(games=len(rows)), salience=scaled(len(broke), 4) * .7)


def _profile(row, G=None):
    ff = factors(row)
    return dict(ff, three_rate=ratio(num(row.get('team_fg3a')), num(row.get('team_fga'))),
                ortg=ratio(num(row.get('team_pts')), num(row.get('team_poss'))),
                drtg=ratio(num(row.get('opponent_pts')), num(row.get('opponent_poss'))))


# ------------------------------------------------------------------ March lens

@computes('march.profile', 'march.results', needs=('history',))
def march(G, M):
    positions = {p['name']: (p.get('position') or '') for p in ((G.parsed or {}).get('players') or {}).values()}
    for team in G.teams:
        rows = G.season_rows(team)
        if not rows:
            continue
        totals = season_totals(rows)
        ff = factors(totals)
        ft = ratio(totals.get('team_ftm'), totals.get('team_fta'))
        three_points = ratio(3 * (totals.get('team_fg3m') or 0), totals.get('team_pts'))
        parts = [f'FT% {ft:.1f}' if ft is not None else None, f'TO% {ff["tov"]:.1f}' if ff['tov'] is not None else None,
                 f'OREB% {ff["orb"]:.1f}' if ff['orb'] is not None else None,
                 f'{three_points:.1f}% of points from three' if three_points is not None else None]
        guards = [r for rows_ in G.player_history.get(team, {}).values() for r in rows_
                  if positions.get(r['player'], '').startswith('G')]
        if guards:
            tov = sum(num(r.get('tov')) or 0 for r in guards)
            plays = sum((num(r.get('fga')) or 0) + .44 * (num(r.get('fta')) or 0) + (num(r.get('tov')) or 0) for r in guards)
            if plays:
                parts.append(f'guards turn it over on {100 * tov / plays:.1f}% of their plays')
        M.add('march.profile', ['march-profile', G.side(team)], f'{team} March profile',
              f'{team} season before this game ({len(rows)} games): ' + ', '.join(p for p in parts if p),
              dict(ft_pct=r1(ft), tov_pct=r1(ff['tov']), orb_pct=r1(ff['orb']), three_point_share=r1(three_points)),
              team=team, sample=dict(games=len(rows)), salience=.35)
        close = [r for r in rows if abs((num(r.get('team_pts')) or 0) - (num(r.get('opponent_pts')) or 0)) <= 5]
        top = [r for r in rows if ((G.kenpom.get(r.get('opponent')) or {}).get('kenpom_rank') or 999) <= 50]
        include = G.margin <= 5 or ((G.kenpom.get(G.opp(team)) or {}).get('kenpom_rank') or 999) <= 50
        M.add('march.results', ['march-results', G.side(team)], f'{team} March-style results',
              f'{team} before this game: {sum(map(_won, close))}-{len(close) - sum(map(_won, close))} in games decided by 5 '
              f'or fewer, {sum(map(_won, top))}-{len(top) - sum(map(_won, top))} against the KenPom top 50'
              + ('; this game adds to one of those' if include else ''),
              dict(close=[sum(map(_won, close)), len(close) - sum(map(_won, close))],
                   top50=[sum(map(_won, top)), len(top) - sum(map(_won, top))]),
              team=team, sample=dict(games=len(rows)), salience=.45 if include else .2)


__all__ = ['espn_line', 'tier', 'game_pace']
