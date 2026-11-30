"""Kalshi's game-winner markets: what the market thinks, before and during a game (public data, no key).

Each men's game is an event in series ``KXNCAAMBGAME`` (ticker ``KXNCAAMBGAME-26NOV28LOUCREI``: date, then
Kalshi's team codes) with one "<team> wins" market per side. ``find_game`` matches an event to our game by its date
code and both teams' names (``yes_sub_title``, resolved through ``utility.external_teams``).

A market's probability is the midpoint of the best bid and ask when the spread is at most 10 cents, otherwise the
last trade. The two sides are normalized to sum to 1, so the number is the market's P(away wins) with Kalshi's
spread removed.

``price_history`` reads one-minute candlesticks; ``align`` places them on the game clock through ESPN's per-play
wall-clock times, so a chart can draw the market next to the model. Histories of finished games are cached on disk
(``.local/kalshi``) like ESPN's play-by-play.
"""
from datetime import date, datetime, timedelta, timezone
import gzip
import json
from pathlib import Path
import threading
import time
from zoneinfo import ZoneInfo

from utility.external_http import SourceError, get_json, session

API = 'https://api.elections.kalshi.com/trade-api/v2'
SERIES = 'KXNCAAMBGAME'
CACHE = Path(__file__).resolve().parents[1] / '.local/kalshi'
EASTERN = ZoneInfo('America/New_York')
DAY_TTL, LIVE_TTL = 600, 20
MAX_SPREAD = 0.10
_cache, _lock = {}, threading.Lock()
_client = None


def _http():
    global _client
    if _client is None:
        _client = session(retries=1)
    return _client


def _cached(key, ttl, load):
    with _lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < ttl:
            return hit[1]
    value = load()
    with _lock:
        _cache[key] = (time.monotonic(), value)
    return value


def date_code(day):
    """Kalshi's date in an event ticker: 2026-11-28 -> '26NOV28'."""
    return f'{day:%y}{day:%b}{day:%d}'.upper()


def _float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def market_price(bid, ask, last):
    """Mid of a tight market, else the last trade; None when nothing usable."""
    if bid is not None and ask is not None and 0 < ask and ask - bid <= MAX_SPREAD:
        return (bid + ask) / 2
    return last if last is not None and 0 < last < 1 else None


def pair_probability(away_price, home_price):
    """P(away wins) from both sides' prices, normalized to remove the spread; one side alone is used as is."""
    if away_price is not None and home_price is not None and away_price + home_price > 0:
        return away_price / (away_price + home_price)
    if away_price is not None:
        return away_price
    if home_price is not None:
        return 1 - home_price
    return None


def day_markets(day, client=None):
    """Every game-winner market whose event ticker carries ``day``'s date code (cached ten minutes)."""
    client = client or _http()
    start = datetime.combine(day, datetime.min.time(), tzinfo=EASTERN)

    def load():
        markets, cursor = [], None
        for _ in range(10):
            params = dict(series_ticker=SERIES, limit=1000, min_close_ts=int(start.timestamp()),
                          max_close_ts=int((start + timedelta(days=6)).timestamp()))
            if cursor:
                params['cursor'] = cursor
            data, _ = get_json(client, f'{API}/markets', per_minute=60, params=params, timeout=20)
            markets += data.get('markets') or []
            cursor = data.get('cursor')
            if not cursor:
                break
        code = f'-{date_code(day)}'
        return [m for m in markets if code in (m.get('event_ticker') or '')]

    return _cached(('day', day.isoformat()), DAY_TTL, load)


def find_game(markets, away, home, index):
    """``{event_ticker, tickers: {team: ticker}, markets: {team: market}}`` for our game, or None."""
    events = {}
    for market in markets:
        events.setdefault(market.get('event_ticker'), []).append(market)
    found = []
    for ticker, rows in events.items():
        sides = {}
        for market in rows:
            team = index.resolve(market.get('yes_sub_title'))
            if team:
                sides[team] = market
        if set(sides) == {away, home}:
            found.append(dict(event_ticker=ticker, tickers={t: m['ticker'] for t, m in sides.items()}, markets=sides))
    return found[0] if len(found) == 1 else None


def current_probability(game, away, home):
    """The market's P(away wins) right now from ``find_game``'s markets (already fetched)."""
    prices = {}
    for team in (away, home):
        market = game['markets'][team]
        prices[team] = market_price(_float(market.get('yes_bid_dollars')), _float(market.get('yes_ask_dollars')),
                                    _float(market.get('last_price_dollars')))
    return pair_probability(prices[away], prices[home])


def candles(ticker, start, end, client=None):
    """``[(unix seconds at the minute's end, price)]`` for one market."""
    client = client or _http()
    data, _ = get_json(client, f'{API}/series/{SERIES}/markets/{ticker}/candlesticks', per_minute=60, timeout=20,
                       params=dict(start_ts=int(start), end_ts=int(end), period_interval=1))
    out = []
    for candle in data.get('candlesticks') or []:
        bid = _float(((candle.get('yes_bid') or {}).get('close_dollars')))
        ask = _float(((candle.get('yes_ask') or {}).get('close_dollars')))
        last = _float(((candle.get('price') or {}).get('close_dollars')))
        price = market_price(bid, ask, last)
        if price is not None and candle.get('end_period_ts'):
            out.append((int(candle['end_period_ts']), price))
    return out


def price_history(game, away, home, start, end, final=False, client=None):
    """``[(unix seconds, P(away wins))]`` from both markets' candles; finished games come from the disk cache."""
    path = CACHE / f"{game['event_ticker']}.json.gz"
    if final and path.exists():
        try:
            return [tuple(point) for point in json.loads(gzip.decompress(path.read_bytes()))]
        except (OSError, ValueError):
            path.unlink(missing_ok=True)
    series = {team: dict(candles(game['tickers'][team], start, end, client)) for team in (away, home)}
    stamps = sorted(set(series[away]) | set(series[home]))
    points, last = [], {away: None, home: None}
    for stamp in stamps:
        for team in (away, home):
            if stamp in series[team]:
                last[team] = series[team][stamp]
        probability = pair_probability(last[away], last[home])
        if probability is not None:
            points.append((stamp, round(probability, 4)))
    if final and points:
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(json.dumps(points).encode()))
    return points


def _parse_time(value):
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00')).timestamp()
    except ValueError:
        return None


def align(history, raw_plays, elapsed_of):
    """Market points on the game clock: ``[{t: elapsed seconds, p}]``.

    ``raw_plays`` are ESPN payload plays (``wallclock`` ISO times); ``elapsed_of(play)`` gives a play's elapsed game
    seconds. Each market minute takes the elapsed time of the last play logged before it. Points before the first
    play collapse into one tipoff point (the last pregame price); nothing after the last play is kept.
    """
    clock = []
    for play in raw_plays:
        stamp, elapsed = _parse_time(play.get('wallclock')), elapsed_of(play)
        if stamp is not None and elapsed is not None:
            if clock and elapsed < clock[-1][1]:
                elapsed = clock[-1][1]
            clock.append((stamp, elapsed))
    if not clock or not history:
        return []
    clock.sort()
    first, last = clock[0][0], clock[-1][0]
    pregame = [p for stamp, p in history if stamp <= first]
    points = [dict(t=0, p=pregame[-1])] if pregame else []
    index = 0
    for stamp, probability in history:
        if stamp <= first or stamp > last + 60:
            continue
        while index + 1 < len(clock) and clock[index + 1][0] <= stamp:
            index += 1
        points.append(dict(t=clock[index][1], p=probability))
    return points


def game_market(connection, game, payload=None, live=False, index=None):
    """Cached wrapper: live results for ``LIVE_TTL`` seconds, finished games for ``DAY_TTL`` (their history is on disk)."""
    key = ('game', str(game['date'])[:10], game['away_team'], game['home_team'], bool(payload))
    return _cached(key, LIVE_TTL if live else DAY_TTL, lambda: _game_market(connection, game, payload, live, index))


def _game_market(connection, game, payload=None, live=False, index=None):
    """``{probability, pregame, points, event_ticker}`` for ``game`` (away_team, home_team, date), or None.

    ``points`` (the price on the game clock) needs the ESPN ``payload``; without one only the current price is read.
    Any Kalshi failure returns None: the market line is optional everywhere it appears.
    """
    from utility.external_teams import load_team_index
    from utility.util import get_season
    from modeling.win_probability import elapsed_seconds, HALF, OVERTIME
    from utility.espn_game_summary import clock_seconds
    day = date.fromisoformat(str(game['date'])[:10])
    try:
        index = index or load_team_index(connection, get_season(day))
        if live:  # A live price is at most LIVE_TTL old; otherwise the day's markets are reused for DAY_TTL.
            with _lock:
                hit = _cache.get(('day', day.isoformat()))
                if hit and time.monotonic() - hit[0] >= LIVE_TTL:
                    _cache.pop(('day', day.isoformat()))
        match = find_game(day_markets(day), game['away_team'], game['home_team'], index)
        if not match:
            return None
        result = dict(event_ticker=match['event_ticker'], probability=current_probability(match, game['away_team'], game['home_team']),
                      pregame=None, points=[])
        plays = (payload or {}).get('plays') or []
        if plays:
            stamps = [_parse_time(p.get('wallclock')) for p in plays if p.get('wallclock')]
            stamps = [s for s in stamps if s]
            if stamps:
                start, end = min(stamps) - 3 * 3600, max(stamps) + 600

                def elapsed_of(play):
                    period = (play.get('period') or {}).get('number')
                    seconds = clock_seconds((play.get('clock') or {}).get('displayValue'))
                    if not period or seconds is None:
                        return None
                    return elapsed_seconds(int(period), min(seconds, HALF if int(period) <= 2 else OVERTIME))

                history = price_history(match, game['away_team'], game['home_team'], start, end, final=not live)
                result['points'] = align(history, plays, elapsed_of)
                result['pregame'] = result['points'][0]['p'] if result['points'] and result['points'][0]['t'] == 0 else None
        return result
    except (SourceError, ValueError, KeyError):
        return None
