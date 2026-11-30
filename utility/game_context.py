"""Everything outside our own model that frames one game: the betting market, T-Rank, travel and rest, officials.

``game_context(connection, game, prediction)`` reads only stored data plus Kalshi's public prices (cached), and every
part is optional: a missing source leaves its key ``None``. ``compare`` sets the market and T-Rank beside our own
pregame forecast in the same terms (the away team's spread, the total, the away team's chance to win).
"""
from datetime import date

from utility.game_broadcasts import alias_index
from utility.market_lines import (SPREAD_SD, line_history, lines_for_events, market_view, spread_for,
                                  spread_probability)


def _event_id(connection, game):
    from utility.game_assessment_context import _listing, _mappings
    listing = _listing(connection, str(game['date'])[:10], game['away_team'], game['home_team'], alias_index(_mappings(connection)))
    return (listing or {}).get('source_event_id') if (listing or {}).get('source') == 'espn' else None, listing


def model_numbers(prediction, away, home, metrics=None):
    """Our forecast as (away spread, total, P(away wins)): medians of each team's score distribution, and the
    win probability the forecast's metrics give (else the normal approximation of the margin)."""
    if not prediction or not isinstance(prediction.get(away), dict) or not isinstance(prediction.get(home), dict):
        return None
    a, h = prediction[away], prediction[home]
    try:
        a_mid, h_mid = float(a['median_pts']), float(h['median_pts'])
    except (KeyError, TypeError, ValueError):
        return None
    spread = h_mid - a_mid  # The away team's line: negative when the model favors it.
    spread_sd = None
    try:
        spread_sd = ((float(a['q90']) - float(a['q10'])) ** 2 + (float(h['q90']) - float(h['q10'])) ** 2) ** 0.5 / 2.5631
    except (KeyError, TypeError, ValueError):
        pass
    probability = spread_probability(spread, spread_sd or SPREAD_SD)
    simulated = (((metrics or {}).get('win_probability') or {}).get(away) or {}).get('p50')
    if isinstance(simulated, (int, float)) and 0 <= simulated <= 1:
        probability = float(simulated)  # The forecast's own simulation, as the game page shows it.
    return dict(spread=round(spread, 1), total=round(a_mid + h_mid, 1), win_probability=round(probability, 3))


def torvik_numbers(connection, game, neutral):
    from utility.torvik import latest_ratings, national_averages, predicted_margin
    ratings = latest_ratings(connection, str(game['date'])[:10], game.get('season'))
    away, home = ratings.get(game['away_team']), ratings.get(game['home_team'])
    averages = national_averages(ratings)
    if not away or not home or not averages:
        return None
    margin, total, possessions = predicted_margin(home, away, averages, neutral=bool(neutral))
    return dict(spread=round(margin, 1), total=round(total, 1), possessions=round(possessions, 1),
                win_probability=round(spread_probability(margin), 3), ranking_date=str(home['ranking_date'])[:10],
                ranks={game['away_team']: away['trank'], game['home_team']: home['trank']},
                barthag={game['away_team']: round(away['barthag'], 3), game['home_team']: round(home['barthag'], 3)},
                wab={game['away_team']: away['wab'], game['home_team']: home['wab']})


def compare(model, market, away):
    """Where our model and the market differ, in points of the away spread and the total."""
    if not model or not market:
        return None
    market_spread = (market.get('spread') or {}).get(away)
    out = dict(spread_edge=None, total_edge=None, probability_edge=None)
    if market_spread is not None:
        out['spread_edge'] = round(model['spread'] - market_spread, 1)
    if market.get('total') is not None:
        out['total_edge'] = round(model['total'] - market['total'], 1)
    p = (market.get('win_probability') or {}).get(away)
    if p is not None:
        out['probability_edge'] = round(model['win_probability'] - p, 3)
    return out


def game_context(connection, game, prediction=None, metrics=None, kalshi=True, live=False):
    """The context for ``game`` (gameid, date, season, away_team, home_team, neutral_site)."""
    from utility import officials, venues
    away, home = game['away_team'], game['home_team']
    event_id, listing = _event_id(connection, game)
    neutral = game.get('neutral_site')
    if neutral is None and listing:
        neutral = listing.get('neutral_site')
    lines = lines_for_events(connection, [event_id]).get(str(event_id)) if event_id else None
    market = market_view(lines, away, home)
    if market and event_id:
        history = line_history(connection, event_id)
        if history:
            market['history'] = [dict(captured_at=row['captured_at'], spread=spread_for(row, away), total=row['total'],
                                      books=row['books']) for row in history]
    model = model_numbers(prediction, away, home, metrics)
    if market:
        market['away_spread'] = market['spread'].get(away)
    result = dict(espn_event_id=event_id, market=market, model=model, torvik=torvik_numbers(connection, game, neutral),
                  kalshi=None, travel=None, officials=None)
    result['model_vs_market'] = compare(model, market, away)
    finished = bool(listing and (listing.get('is_final') or listing.get('status_state') == 'post'))
    if kalshi and not finished:  # After the final a settled market reads 0 or 1; the chart shows how it got there.
        from utility.kalshi import game_market
        found = game_market(connection, dict(game, date=str(game['date'])[:10]), live=live)
        if found and found.get('probability') is not None:
            result['kalshi'] = dict(event_ticker=found['event_ticker'], away_probability=round(found['probability'], 3))
    try:
        result['travel'] = venues.game_context(connection, dict(game, season=game.get('season') or _season(game)), event_id)
    except (KeyError, ValueError):
        result['travel'] = None
    result['officials'] = officials.game_crew(connection, event_id)
    return result


def _season(game):
    from utility.util import get_season
    return get_season(date.fromisoformat(str(game['date'])[:10]))


def _line(away_spread, away, home):
    if away_spread is None:
        return None
    if away_spread == 0:
        return "a pick'em"
    return f'{away} -{abs(away_spread):g}' if away_spread < 0 else f'{home} -{away_spread:g}'


def setting_items(context, away, home):
    """Pivot's "The setting" note before tipoff: the line against our forecast, the trip, the whistle. [] if nothing."""
    if not context:
        return []
    items = []
    market, model, torvik = context.get('market'), context.get('model'), context.get('torvik')
    if market and market.get('away_spread') is not None:
        text = f"The market has {_line(market['away_spread'], away, home)}"
        if market.get('total') is not None:
            text += f", total {market['total']:g}"
        if model:
            text += f"; Courtside has {_line(model['spread'], away, home)}"
        if torvik:
            text += f" and T-Rank {_line(torvik['spread'], away, home)}"
        items.append(text + '.')
    elif torvik:
        items.append(f"T-Rank has {_line(torvik['spread'], away, home)}, total {torvik['total']:g}.")
    travel = context.get('travel') or {}
    for name in (away, home):
        team = (travel.get('teams') or {}).get(name) or {}
        bits = []
        if team.get('miles') and team['miles'] >= 500 and not team.get('at_home'):
            bits.append(f"{team['miles']:,} miles from home")
        if team.get('time_zones') and abs(team['time_zones']) >= 2:
            bits.append(f"{abs(team['time_zones'])} time zones {'east' if team['time_zones'] > 0 else 'west'}")
        if team.get('days_rest') == 1:
            bits.append('on the second of back-to-back days')
        elif team.get('games_last_7', 0) >= 3:
            bits.append(f"in its {team['games_last_7'] + 1}th game in eight days")
        if bits:
            items.append(f"{name} plays {', '.join(bits)}.")
    if travel.get('elevation_ft') and travel['elevation_ft'] >= 4000:
        items.append(f"The floor sits at {travel['elevation_ft']:,} feet.")
    crew = context.get('officials') or {}
    total = crew.get('crew_fouls_above_average')
    if total is not None and abs(total) >= 2:
        items.append(f"This crew's games run {abs(total):g} {'more' if total > 0 else 'fewer'} fouls per 40 minutes than "
                     f"average, after both teams' habits.")
    return items
