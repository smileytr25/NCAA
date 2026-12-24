"""Load one game's ESPN play-by-play and turn it into a win-probability series.

Final games read the payload from the play-by-play cache (``.local/espn/``,
shared with the backfill and the booklet build) and fetch it once if it is
missing. Live games refetch, at most every ``LIVE_SECONDS``. Any failure
returns ``None`` with a reason: the chart is optional everywhere it appears.
"""
import gzip
import json
import threading
import time

from modeling.win_probability import away_win_probability, elapsed_seconds, score_changes, win_probability_series
from utility.espn_game_summary import _plays, fetch_summary, map_sides
from utility.game_assessment_context import _listing, _mappings, _prediction_teams, _rows, verified_archive
from utility.game_broadcasts import alias_index
from utility.market_lines import anchor_priors, pregame_line, spread_for

LIVE_SECONDS = 20
_live = {}
_lock = threading.Lock()


def _cache_path(event_id):
    from scraper.pbp_backfill import CACHE_DIR
    return CACHE_DIR / f'{event_id}.json.gz'


def _payload(event_id, live):
    if live:
        with _lock:
            hit = _live.get(event_id)
            if hit and time.monotonic() - hit[0] < LIVE_SECONDS:
                return hit[1], None
        payload, reason = fetch_summary(event_id)
        if payload is not None:
            with _lock:
                _live[event_id] = (time.monotonic(), payload)
        return payload, reason
    path = _cache_path(event_id)
    if path.exists():
        try:
            return json.loads(gzip.decompress(path.read_bytes())), None
        except (OSError, ValueError):
            path.unlink(missing_ok=True)
    payload, reason = fetch_summary(event_id)
    completed = (((payload or {}).get('header') or {}).get('competitions') or [{}])[0].get('status', {}).get('type', {}).get('completed')
    if payload is not None and completed:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(json.dumps(payload, separators=(',', ':')).encode()))
    return payload, reason


def stored_prediction(connection, game, aliases=None):
    """The pregame forecast already on file (archive first, then the site's cache); never recomputes."""
    game = dict(game, date=str(game['date'])[:10])
    aliases = aliases if aliases is not None else alias_index(_mappings(connection))
    archived = verified_archive(connection, game, aliases)
    if archived:
        return archived['teams']
    for row in _rows(connection, 'SELECT prediction_json FROM game_point_predictions WHERE team=%s AND opponent=%s AND gamedate=%s',
                     (game['away_team'], game['home_team'], str(game['date'])[:10])):
        value = row['prediction_json']
        prediction = json.loads(value) if isinstance(value, str) else value
        teams = _prediction_teams(prediction, game, aliases)
        if teams and prediction.get('method') != 'gamma_poisson_live':
            return teams
    return None


def espn_game(connection, game, mappings=None):
    """``(context, reason)``: the ESPN payload for ``game`` with its teams mapped onto ours.

    ``context`` holds ``payload``, ``mapped`` (see ``map_sides``), ``listing``, ``live`` and ``event_id``.
    """
    game = dict(game, date=str(game['date'])[:10])
    mappings = mappings if mappings is not None else _mappings(connection)
    aliases = alias_index(mappings)
    listing = _listing(connection, game['date'], game['away_team'], game['home_team'], aliases)
    event_id = listing.get('source_event_id') if listing and listing.get('source') == 'espn' else None
    if not event_id:
        return None, 'no ESPN event is linked to this game'
    live = listing.get('status_state') == 'in' or game.get('score_status') == 'in_progress'
    payload, reason = _payload(str(event_id), live)
    if payload is None:
        return None, reason
    mapped = map_sides(payload, game['away_team'], game['home_team'], mappings, listing)
    if not mapped:
        return None, 'ESPN teams could not be matched to this game'
    return dict(payload=payload, mapped=mapped, listing=listing, live=live, event_id=str(event_id)), None


def market_anchor(connection, teams, game, event_id):
    """``(teams, line)``: the priors anchored to the stored pregame consensus, or unchanged with ``None``."""
    try:
        line = pregame_line(connection, event_id)
    except Exception:  # noqa: BLE001 - no market table or an unreadable row: use the forecast as is
        return teams, None
    if not isinstance(line, dict) or not isinstance(line.get('home_spread'), (int, float)):
        return teams, None
    anchored = anchor_priors(teams, game['away_team'], game['home_team'], line)
    return (anchored, line) if anchored is not teams else (teams, None)


def game_win_probability(connection, game, prediction, context=None, market=False):
    """``(series, reason)`` for ``game`` (gameid, date, away_team, home_team) under ``prediction``.

    With ``market``, ``series['market']`` adds Kalshi's price for the away team on the same clock (``utility.kalshi``),
    when Kalshi listed the game; it is left out otherwise.

    When a pregame betting line is stored for the game, the prior starts from it (``market_anchor``): the forecast's
    medians move to the market's margin and total and keep their spread, which is more accurate in every phase of the
    game (``utility.market_lines.MARKET_PRIOR_WEIGHT``). ``series['prior']`` says which was used.
    """
    if not prediction:
        return None, 'no pregame forecast is on file for this game'
    game = dict(game, date=str(game['date'])[:10])
    mappings = _mappings(connection)
    teams = _prediction_teams(prediction, game, alias_index(mappings))
    if not teams:
        return None, 'the pregame forecast does not cover both teams'
    if context is None:
        context, reason = espn_game(connection, game, mappings)
        if context is None:
            return None, reason
    teams, line = market_anchor(connection, teams, game, context.get('event_id'))
    plays = _plays(context['payload'])
    if not plays:
        return None, 'ESPN has no play-by-play for this game yet'
    live, listing = context['live'], context['listing']
    changes = score_changes(plays, context['mapped']['homeaway'][game['away_team']] == 'away')
    status = ((context['payload'].get('header') or {}).get('competitions') or [{}])[0].get('status') or {}
    final = (status.get('type') or {}).get('completed') is True or listing.get('is_final') is True
    live = live and not final
    series = win_probability_series(teams, game['away_team'], game['home_team'], changes, final=final)
    if not series:
        return None, 'not enough play-by-play to chart'
    if live:  # Between baskets the clock still runs: one more point at the latest play, if time has passed.
        latest = next((play for play in reversed(plays) if play.get('seconds') is not None and play['period'] >= 1), None)
        end = series['points'][-1]
        if latest:
            now = elapsed_seconds(latest['period'], latest['seconds'])
            if now > end['t']:
                p = away_win_probability(teams[game['away_team']], teams[game['home_team']], end['a'], end['h'], now, latest['period'])
                series['points'].append(dict(t=now, p=round(p, 4), a=end['a'], h=end['h'], text='Now'))
                series['now'] = now
    series.update(live=live, final=final, espn_event_id=context['event_id'], prior='market' if line else 'forecast',
                  market_line=dict(away_spread=spread_for(line, game['away_team']), total=line.get('total')) if line else None)
    if market:
        from utility.kalshi import game_market
        found = game_market(connection, game, context['payload'], live=live)
        if found and len(found.get('points') or []) >= 2:
            series.update(market=found['points'], market_source='Kalshi', market_event=found['event_ticker'])
    return series, None
