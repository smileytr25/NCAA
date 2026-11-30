"""Import betting lines and title futures from CollegeBasketballData, The Odds API and Kalshi.

    python -m scraper.market_lines_scraper cbbd                       # rolling window: 3 days back, 7 ahead (2 calls)
    python -m scraper.market_lines_scraper cbbd --season 2025-26      # a whole season into market_lines (~6 calls)
    python -m scraper.market_lines_scraper cbbd --history 2014 2025   # older seasons to .local/bulk/lines (offline fits)
    python -m scraper.market_lines_scraper odds                       # every US book's current lines (3 credits)
    python -m scraper.market_lines_scraper futures                    # title odds: The Odds API (1 credit) and Kalshi
    python -m scraper.market_lines_scraper all                        # cbbd + odds + futures, each within its budget

Free plans, so every paid call is budgeted (``Budget``):

* CollegeBasketballData: 1,000 calls a month. A response holds at most 3,000 games, so a season is read in date
  pages; the daily window is two calls. Calls stop while fewer than ``CBBD_RESERVE`` remain.
* The Odds API: 500 credits a month (a call costs markets x regions). Before spending, the free ``/sports`` call
  reads the month's usage; a run may only bring the month to its pro-rated share of the plan (day 10 of 30: a third),
  less a reserve, so extra manual runs early in the month cannot starve its end. Futures run once a day.
* Kalshi's market data is public and free.

Keys come from ``CBBD_API_KEY`` and ``ODDS_API_KEY`` and are never printed; error messages show host and path only.

Paid responses are kept for two hours in ``.local/market-cache`` (``PaidCache``): the CI runner replays a job whose
snapshot lost a publication race, and the replay must not pay for the same data twice.
"""
import argparse
import calendar
import gzip
import hashlib
import json
import time
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from utility.db import get_db_connection
from utility.external_http import SourceError, get, get_json, session
from utility.external_teams import load_team_index
from utility.game_broadcasts import pair_matches
from utility.market_lines import (american_odds, ensure_schema, implied_probability, moneyline, now_iso, number,
                                  record_usage, upsert_lines, usage)
from utility.util import arizona_today, get_season

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / '.local/bulk/lines'
PAID_CACHE = ROOT / '.local/market-cache'
PAID_TTL = 2 * 3600
EASTERN = ZoneInfo('America/New_York')

CBBD = 'https://api.collegebasketballdata.com'
CBBD_PAGE = 3000
CBBD_MONTHLY = 1000
CBBD_RESERVE = 100

ODDS = 'https://api.the-odds-api.com/v4'
ODDS_MONTHLY = 500
ODDS_RESERVE = 25
ODDS_MARKETS = ('h2h', 'spreads', 'totals')

KALSHI = 'https://api.elections.kalshi.com/trade-api/v2'
KALSHI_TITLE_SERIES = 'KXMARMAD'


class BudgetExceeded(RuntimeError):
    pass


def season_year(season):
    return int(season[:4]) + 1


class PaidCache:
    """Recent paid responses on disk, keyed by service, path and parameters (never the key itself)."""

    def __init__(self, directory=PAID_CACHE, ttl=PAID_TTL, clock=time.time):
        self.directory, self.ttl, self.clock = Path(directory), ttl, clock

    def _path(self, service, path, params):
        name = json.dumps([service, path, sorted((k, str(v)) for k, v in params.items() if k != 'apiKey')])
        return self.directory / f'{service}-{hashlib.sha256(name.encode()).hexdigest()[:24]}.json'

    def get(self, service, path, params):
        file = self._path(service, path, params)
        try:
            item = json.loads(file.read_text())
        except (OSError, ValueError):
            return None
        return item if self.clock() - item.get('at', 0) < self.ttl else None

    def put(self, service, path, params, data, headers):
        self.directory.mkdir(parents=True, exist_ok=True)
        self._path(service, path, params).write_text(json.dumps(dict(at=self.clock(), data=data, headers=headers)))


class _Cached:
    """A response read back from ``PaidCache``: the same ``headers`` interface as ``requests``."""

    def __init__(self, headers):
        self.headers = headers or {}


# ---------------------------------------------------------------------------------------------------- CBBD

class Cbbd:
    def __init__(self, connection, client, key, dry_run=False, cache=None):
        self.connection, self.client, self.key, self.dry_run = connection, client, key, dry_run
        self.cache = cache or PaidCache()
        self.calls = 0
        self.remaining = None

    def call(self, path, **params):
        hit = self.cache.get('cbbd', path, params)
        if hit is not None:
            return hit['data']
        if self.remaining is not None and self.remaining < CBBD_RESERVE:
            raise BudgetExceeded(f'CollegeBasketballData: {self.remaining} calls left this month (reserve {CBBD_RESERVE})')
        data, response = get_json(self.client, CBBD + path, per_minute=30, params=params,
                                  headers={'Authorization': f'Bearer {self.key}'})
        self.cache.put('cbbd', path, params, data, {'x-calllimit-remaining': response.headers.get('x-calllimit-remaining')})
        self.calls += 1
        left = response.headers.get('x-calllimit-remaining')
        self.remaining = int(left) if left and left.isdigit() else self.remaining
        if not self.dry_run:
            record_usage(self.connection, 'cbbd', calls=1, credits=1, remaining=self.remaining)
        if not isinstance(data, list):
            raise SourceError(f'CollegeBasketballData {path} returned {type(data).__name__}, expected a list')
        return data

    def paged(self, path, season, start=None, end=None):
        """Every row for ``season`` (optionally within dates), following the 3,000-row cap by start date."""
        rows, seen, cursor = [], set(), start
        while True:
            params = dict(season=season_year(season))
            if cursor:
                params['startDateRange'] = cursor.isoformat()
            if end:
                params['endDateRange'] = end.isoformat()
            page = self.call(path, **params)
            fresh = [row for row in page if (row.get('gameId') or row.get('id')) not in seen]
            for row in fresh:
                seen.add(row.get('gameId') or row.get('id'))
            rows += fresh
            if len(page) < CBBD_PAGE:
                return rows
            last = max(datetime.fromisoformat(row['startDate'].replace('Z', '+00:00')) for row in page).date()
            if cursor and last <= cursor or not fresh:
                raise SourceError(f'CollegeBasketballData {path} paging stalled at {last}')
            cursor = last  # Inclusive: the boundary day is read again and its games de-duplicated.


def cbbd_rows(games, lines, index, season):
    """``market_lines`` rows from CBBD games (for ESPN ids) and lines; teams resolved to ours."""
    by_id = {game['id']: game for game in games}
    rows, unknown = [], set()
    captured = now_iso()
    for item in lines:
        game = by_id.get(item.get('gameId'))
        if not game or not game.get('sourceId') or not item.get('lines'):
            continue
        home = index.resolve(item.get('homeTeam'))
        away = index.resolve(item.get('awayTeam'))
        if not home or not away:
            if item.get('homeConference') and item.get('awayConference'):
                unknown |= {name for name, team in ((item.get('homeTeam'), home), (item.get('awayTeam'), away)) if not team}
            continue
        day = cbbd_day(game['startDate'])
        for line in item['lines']:
            row = dict(source='cbbd', provider=str(line.get('provider') or 'unknown')[:60], espn_event_id=str(game['sourceId']),
                       season=season, game_date=day, home_team=home, away_team=away,
                       home_spread=number(line.get('spread')), total=number(line.get('overUnder')),
                       home_moneyline=moneyline(line.get('homeMoneyline')), away_moneyline=moneyline(line.get('awayMoneyline')),
                       open_home_spread=number(line.get('spreadOpen')), open_total=number(line.get('overUnderOpen')),
                       books=1, commence_at=game['startDate'], captured_at=captured)
            if any(row[key] is not None for key in ('home_spread', 'total', 'home_moneyline')):
                rows.append(row)
    return rows, sorted(unknown)


def cbbd_day(start):
    """The game's calendar date in US Eastern time (late West Coast tips are past midnight UTC)."""
    return datetime.fromisoformat(start.replace('Z', '+00:00')).astimezone(EASTERN).date().isoformat()


def run_cbbd(connection, args, client):
    key = os.getenv('CBBD_API_KEY')
    if not key:
        print('CBBD_API_KEY is not set; skipping CollegeBasketballData.', flush=True)
        return
    api = Cbbd(connection, client, key, args.dry_run)
    if args.history:
        first, last = args.history
        HISTORY.mkdir(parents=True, exist_ok=True)
        for year in range(first, last + 1):
            season = f'{year - 1}-{str(year)[-2:]}'
            path = HISTORY / f'lines_{year}.json.gz'
            if path.exists() and not args.refresh:
                print(f'{season}: already saved ({path.name})', flush=True)
                continue
            games, lines = api.paged('/games', season), api.paged('/lines', season)
            by_id = {game['id']: game for game in games}
            keep = [dict(espn_event_id=str(by_id[i['gameId']]['sourceId']), start=by_id[i['gameId']]['startDate'],
                         home=i['homeTeam'], away=i['awayTeam'], neutral=by_id[i['gameId']].get('neutralSite'),
                         home_points=i.get('homeScore'), away_points=i.get('awayScore'),
                         city=by_id[i['gameId']].get('city'), state=by_id[i['gameId']].get('state'),
                         venue_id=by_id[i['gameId']].get('venueId'), lines=i['lines'])
                    for i in lines if i.get('gameId') in by_id and by_id[i['gameId']].get('sourceId') and i.get('lines')]
            if not args.dry_run:
                path.write_bytes(gzip.compress(json.dumps(keep, separators=(',', ':')).encode()))
            print(f'{season}: {len(keep)} games with lines ({api.calls} calls so far, {api.remaining} left)', flush=True)
        return
    if args.season:
        season, start, end = args.season, None, None
    else:
        today = arizona_today()
        season, start, end = get_season(today), today - timedelta(days=3), today + timedelta(days=7)
    games = api.paged('/games', season, start, end)
    lines = api.paged('/lines', season, start, end)
    index = load_team_index(connection, season)
    rows, unknown = cbbd_rows(games, lines, index, season)
    if not args.dry_run:
        upsert_lines(connection, rows)
        store_cbbd_venues(connection, games, index)
    print(f'CollegeBasketballData {season}: {len(rows)} lines on {len({r["espn_event_id"] for r in rows})} games '
          f'({api.calls} calls, {api.remaining} left this month)' + (f'; unknown D-I names {unknown}' if unknown else ''), flush=True)


def store_cbbd_venues(connection, games, index):
    """Venue city/state and attendance for ESPN events, from CBBD games (fills what ESPN's scoreboard lacks)."""
    from utility.venues import ensure_schema as venue_schema, upsert_game_sites
    venue_schema(connection)
    rows = [dict(espn_event_id=str(game['sourceId']), source='cbbd', venue_id=str(game.get('venueId') or '') or None,
                 venue_name=game.get('venue'), city=game.get('city'), state=game.get('state'),
                 neutral_site=game.get('neutralSite'), attendance=game.get('attendance'))
            for game in games if game.get('sourceId') and game.get('city')]
    upsert_game_sites(connection, rows)


# ---------------------------------------------------------------------------------------------------- The Odds API

class OddsBudget:
    """Pace The Odds API's monthly credits evenly across the month."""

    def __init__(self, monthly=ODDS_MONTHLY, reserve=ODDS_RESERVE, today=None):
        self.monthly, self.reserve = monthly, reserve
        self.today = today or datetime.now(timezone.utc).date()

    def allowance(self):
        days = calendar.monthrange(self.today.year, self.today.month)[1]
        return int((self.monthly - self.reserve) * self.today.day / days)

    def check(self, used, remaining, cost):
        if remaining is not None and remaining - cost < self.reserve:
            raise BudgetExceeded(f'The Odds API: {remaining} credits left, {cost} needed, reserve {self.reserve}')
        if used + cost > self.allowance():
            raise BudgetExceeded(f'The Odds API: {used} credits used this month; {cost} more would pass the '
                                 f'pro-rated allowance of {self.allowance()} for day {self.today.day}')


class OddsApi:
    def __init__(self, connection, client, key, dry_run=False, budget=None, cache=None):
        self.connection, self.client, self.key, self.dry_run = connection, client, key, dry_run
        self.budget = budget or OddsBudget()
        self.cache = cache or PaidCache()
        self.used = self.remaining = None

    def _headers(self, response):
        used, left = response.headers.get('x-requests-used'), response.headers.get('x-requests-remaining')
        if used is not None and str(used).isdigit():
            self.used = int(used)
        if left is not None and str(left).isdigit():
            self.remaining = int(left)

    def refresh_usage(self):
        """``/sports`` is free and reports the month's usage in its headers."""
        _, response = get_json(self.client, f'{ODDS}/sports/', per_minute=20, params={'apiKey': self.key})
        self._headers(response)

    def call(self, path, cost, **params):
        hit = self.cache.get('odds_api', path, params)
        if hit is not None:
            self._headers(_Cached(hit['headers']))
            return hit['data']
        if self.used is None:
            self.refresh_usage()
        self.budget.check(self.used or 0, self.remaining, cost)
        data, response = get_json(self.client, ODDS + path, per_minute=20, params={'apiKey': self.key, **params})
        self.cache.put('odds_api', path, params, data, {key: response.headers.get(key) for key in ('x-requests-used', 'x-requests-remaining')})
        self._headers(response)
        if not self.dry_run:
            record_usage(self.connection, 'odds_api', calls=1, credits=cost, remaining=self.remaining)
        return data


def outcome(market, name=None):
    for item in market.get('outcomes') or []:
        if name is None or item.get('name') == name:
            return item
    return None


def odds_rows(events, listings, index, captured=None):
    """``market_lines`` rows for Odds API events matched to ESPN listings: one per book plus a ``consensus`` row.

    ``listings`` are ``game_broadcasts`` rows (ESPN event id, date, our team names, scheduled time). An event is
    matched when both teams resolve and exactly one listing pairs them within a day of its start time. Events that
    have started are skipped: every stored line is a pregame line.
    """
    captured = captured or now_iso()
    moment = datetime.fromisoformat(captured.replace('Z', '+00:00'))
    rows, unmatched = [], []
    for event in events:
        home, away = index.resolve(event.get('home_team')), index.resolve(event.get('away_team'))
        start = datetime.fromisoformat(str(event.get('commence_time')).replace('Z', '+00:00'))
        if start <= moment:
            continue  # Already tipped: The Odds API is quoting in-play odds, which must never pass for a pregame line.
        listing = match_listing(listings, home, away, start)
        if not listing:
            unmatched.append(f"{event.get('away_team')} at {event.get('home_team')}")
            continue
        books = []
        for book in event.get('bookmakers') or []:
            markets = {market.get('key'): market for market in book.get('markets') or []}
            spread = outcome(markets.get('spreads', {}), event.get('home_team'))
            over = outcome(markets.get('totals', {}), 'Over')
            row = dict(source='odds_api', provider=str(book.get('title') or book.get('key'))[:60],
                       espn_event_id=str(listing['source_event_id']), season=listing['season'],
                       game_date=str(listing['game_date'])[:10], home_team=home, away_team=away,
                       home_spread=number((spread or {}).get('point')), total=number((over or {}).get('point')),
                       home_moneyline=moneyline((outcome(markets.get('h2h', {}), event.get('home_team')) or {}).get('price')),
                       away_moneyline=moneyline((outcome(markets.get('h2h', {}), event.get('away_team')) or {}).get('price')),
                       open_home_spread=None, open_total=None, books=1,
                       commence_at=event.get('commence_time'), captured_at=captured)
            if any(row[key] is not None for key in ('home_spread', 'total', 'home_moneyline')):
                books.append(row)
        if not books:
            continue
        rows += books

        def mid(field):
            values = [row[field] for row in books if row[field] is not None]
            return float(median(values)) if values else None

        probabilities = [p for p in (no_vig_pair(row) for row in books) if p is not None]
        p_home = float(median(probabilities)) if probabilities else None
        rows.append(dict(books[0], provider='consensus', home_spread=mid('home_spread'), total=mid('total'),
                         home_moneyline=american_odds(p_home) if p_home else None,
                         away_moneyline=american_odds(1 - p_home) if p_home else None, books=len(books)))
    return rows, unmatched


def no_vig_pair(row):
    from utility.market_lines import no_vig
    return no_vig(row.get('home_moneyline'), row.get('away_moneyline'))


def match_listing(listings, home, away, start):
    if not home or not away:
        return None
    eastern = start.astimezone(EASTERN).date()
    found = []
    for row in listings:
        day = date.fromisoformat(str(row['game_date'])[:10])
        if abs((day - eastern).days) > 1 or not pair_matches(home, away, row['away_team'], row['home_team'], {}):
            continue
        scheduled = row.get('scheduled_at')
        if scheduled:
            scheduled = scheduled if isinstance(scheduled, datetime) else datetime.fromisoformat(str(scheduled).replace('Z', '+00:00'))
            if scheduled.tzinfo is None:
                scheduled = scheduled.replace(tzinfo=timezone.utc)
            if abs((scheduled - start).total_seconds()) > 12 * 3600:
                continue
        found.append(row)
    return found[0] if len(found) == 1 else None


def load_listings(connection, start, end):
    with connection.cursor() as cursor:
        cursor.execute('''SELECT source_event_id, season, game_date, away_team, home_team, scheduled_at
            FROM game_broadcasts WHERE source='espn' AND game_date BETWEEN %s AND %s''', (start, end))
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]


def run_odds(connection, args, client):
    key = os.getenv('ODDS_API_KEY')
    if not key:
        print('ODDS_API_KEY is not set; skipping The Odds API.', flush=True)
        return
    api = OddsApi(connection, client, key, args.dry_run)
    today = arizona_today()
    try:
        events = api.call('/sports/basketball_ncaab/odds/', cost=len(ODDS_MARKETS), regions='us',
                          markets=','.join(ODDS_MARKETS), oddsFormat='american', dateFormat='iso')
    except BudgetExceeded as error:
        print(f'Skipped: {error}', flush=True)
        return
    listings = load_listings(connection, today - timedelta(days=2), today + timedelta(days=21))
    rows, unmatched = odds_rows(events, listings, load_team_index(connection, get_season(today)))
    if not args.dry_run:
        upsert_lines(connection, rows, snapshot=True)
    games = len({row['espn_event_id'] for row in rows})
    print(f'The Odds API: {games} of {len(events)} games matched, {len(rows)} lines '
          f'({api.used} credits used this month, {api.remaining} left)' +
          (f'; unmatched: {unmatched[:10]}' if unmatched else ''), flush=True)


# ---------------------------------------------------------------------------------------------------- futures

def futures_rows(source, market, season, offers, index, captured_on, captured):
    """``market_futures`` rows from ``(source team, probability, american odds, books)`` offers."""
    rows, unknown = [], []
    for name, probability, odds, books in offers:
        team = index.resolve(name)
        if not team:
            unknown.append(name)
            continue
        rows.append(dict(source=source, market=market, season=season, team=team, source_team=name,
                         probability=probability, american_odds=odds, books=books,
                         captured_on=captured_on, captured_at=captured))
    return rows, unknown


def odds_api_title_offers(events):
    """Median no-vig title probability per team across books (each book's prices normalized to sum to 1)."""
    per_team = {}
    for event in events:
        for book in event.get('bookmakers') or []:
            for market in book.get('markets') or []:
                prices = {o['name']: implied_probability(moneyline(o.get('price'))) for o in market.get('outcomes') or []}
                prices = {name: p for name, p in prices.items() if p}
                total = sum(prices.values())
                if total <= 0:
                    continue
                for name, p in prices.items():
                    per_team.setdefault(name, []).append(p / total)
    return [(name, float(median(values)), american_odds(float(median(values))), len(values))
            for name, values in per_team.items()]


def kalshi_title_offers(client):
    data, _ = get_json(client, f'{KALSHI}/events', per_minute=30,
                       params=dict(series_ticker=KALSHI_TITLE_SERIES, status='open', with_nested_markets='true'))
    offers = []
    for event in data.get('events') or []:
        for market in event.get('markets') or []:
            bid, ask = number(market.get('yes_bid_dollars')), number(market.get('yes_ask_dollars'))
            last = number(market.get('last_price_dollars'))
            price = (bid + ask) / 2 if bid is not None and ask is not None and ask > 0 and ask - bid <= 0.1 else last
            if price is None or price <= 0:
                continue
            offers.append((market.get('yes_sub_title'), price, american_odds(price), None))
    return offers


def stored_today(connection, source, market, day):
    with connection.cursor() as cursor:
        cursor.execute('SELECT 1 FROM market_futures WHERE source=%s AND market=%s AND captured_on=%s LIMIT 1',
                       (source, market, day))
        return cursor.fetchone() is not None


def store_futures(connection, rows):
    if not rows:
        return
    with connection.cursor() as cursor:
        cursor.executemany('''INSERT INTO market_futures (source, market, season, team, source_team, probability,
            american_odds, books, captured_on, captured_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (source, market, season, team, captured_on) DO UPDATE SET probability=EXCLUDED.probability,
            american_odds=EXCLUDED.american_odds, books=EXCLUDED.books, captured_at=EXCLUDED.captured_at''',
            [(r['source'], r['market'], r['season'], r['team'], r['source_team'], r['probability'], r['american_odds'],
              r['books'], r['captured_on'], r['captured_at']) for r in rows])
    connection.commit()


def run_futures(connection, args, client):
    today = arizona_today()
    season, captured = get_season(today), now_iso()
    index = load_team_index(connection, season)
    try:
        if args.dry_run or not stored_today(connection, 'kalshi', 'title', today.isoformat()):
            rows, unknown = futures_rows('kalshi', 'title', season, kalshi_title_offers(client), index, today.isoformat(), captured)
            if not args.dry_run:
                store_futures(connection, rows)
            print(f'Kalshi title odds: {len(rows)} teams' + (f'; unknown {unknown}' if unknown else ''), flush=True)
    except SourceError as error:
        print(f'Kalshi title odds unavailable: {error}', flush=True)
    key = os.getenv('ODDS_API_KEY')
    if not key:
        return
    if not args.dry_run and stored_today(connection, 'odds_api', 'title', today.isoformat()):
        print('The Odds API title odds: already captured today.', flush=True)
        return
    api = OddsApi(connection, client, key, args.dry_run)
    try:
        events = api.call('/sports/basketball_ncaab_championship_winner/odds/', cost=1, regions='us',
                          markets='outrights', oddsFormat='american')
    except BudgetExceeded as error:
        print(f'Skipped title odds: {error}', flush=True)
        return
    rows, unknown = futures_rows('odds_api', 'title', season, odds_api_title_offers(events), index, today.isoformat(), captured)
    if not args.dry_run:
        store_futures(connection, rows)
    print(f'The Odds API title odds: {len(rows)} teams ({api.used} credits used, {api.remaining} left)' +
          (f'; unknown {unknown[:10]}' if unknown else ''), flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('job', choices=('cbbd', 'odds', 'futures', 'all'))
    parser.add_argument('--season', help='cbbd: import a whole season (YYYY-YY)')
    parser.add_argument('--history', nargs=2, type=int, metavar=('FIRST', 'LAST'),
                        help='cbbd: save seasons FIRST..LAST (spring years) to .local/bulk/lines')
    parser.add_argument('--refresh', action='store_true', help='with --history: download saved seasons again')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args(argv)
    load_dotenv()
    client = session()
    failures = []
    with get_db_connection() as connection:
        if not args.dry_run:
            ensure_schema(connection)
        for job, run in (('cbbd', run_cbbd), ('odds', run_odds), ('futures', run_futures)):
            if args.job not in (job, 'all'):
                continue
            try:
                run(connection, args, client)
            except (SourceError, BudgetExceeded) as error:
                connection.rollback()
                failures.append(f'{job}: {error}')
                print(f'{job} failed: {error}', flush=True)
    if failures and args.job != 'all':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
