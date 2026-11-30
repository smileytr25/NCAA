"""Betting lines: odds math, consensus, storage rules, budgets, matching, anchoring and the title board."""
from datetime import date, datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from scraper import market_lines_scraper as scraper
from scraper.game_broadcasts_scraper import espn_side_rows, parse_odds
from utility.external_http import SourceError
from utility.external_teams import TeamIndex
from utility.market_lines import (MARKET_SCHEMA_SQL, american_odds, anchor_priors, consensus, implied_probability,
                                  lines_for_events, market_view, moneyline, no_vig, spread_for, spread_probability,
                                  title_board, upsert_lines)
from utility.sqlite_compat import Connection


def line(provider, spread, total=None, source='cbbd', home='Duke', away='UNC', home_ml=None, away_ml=None, at='2026-11-30T01:00:00+00:00', **extra):
    return dict(source=source, provider=provider, espn_event_id='401', season='2026-27', game_date='2026-11-30',
                home_team=home, away_team=away, home_spread=spread, total=total, home_moneyline=home_ml,
                away_moneyline=away_ml, open_home_spread=extra.get('open'), open_total=None, books=extra.get('books', 1),
                commence_at=None, captured_at=at)


class OddsMathTests(unittest.TestCase):
    def test_american_odds_round_trip(self):
        self.assertAlmostEqual(implied_probability(-200), 2 / 3)
        self.assertAlmostEqual(implied_probability(150), 0.4)
        self.assertEqual(american_odds(2 / 3), -200)
        self.assertEqual(american_odds(0.4), 150)
        self.assertIsNone(american_odds(1.0))
        self.assertEqual(moneyline('+130'), 130)
        self.assertIsNone(moneyline('OFF'))
        self.assertIsNone(moneyline(-50))  # Not an American price.

    def test_vig_is_removed_and_spreads_imply_a_chance(self):
        self.assertAlmostEqual(no_vig(-110, -110), 0.5)
        self.assertAlmostEqual(no_vig(-238, 195), (238 / 338) / (238 / 338 + 100 / 295))
        self.assertIsNone(no_vig(None, -110))
        self.assertAlmostEqual(spread_probability(0), 0.5)
        self.assertGreater(spread_probability(-6), 0.69)  # Home favored by 6: ~70%.
        self.assertAlmostEqual(spread_probability(-6) + spread_probability(6), 1.0)


class ConsensusTests(unittest.TestCase):
    def test_median_per_book_with_flips_and_duplicates(self):
        rows = [line('Draft Kings', -6.5, 158.5, home_ml=-238, away_ml=195, open=-4.5),
                line('Bovada', 4.5, 160.5, home='UNC', away='Duke', home_ml=170, away_ml=-200),  # Listed the other way round.
                line('DraftKings', -7.5, 159.5, source='odds_api', at='2026-11-30T02:00:00+00:00')]  # Same book, newer.
        found = consensus(rows)
        self.assertEqual((found['home_team'], found['books']), ('Duke', 2))
        self.assertEqual(found['home_spread'], -6.0)  # Median of DraftKings' newest -7.5 and Bovada's -4.5 (flipped).
        self.assertEqual(found['total'], 160.0)
        self.assertEqual(found['probability_source'], 'moneyline')
        self.assertEqual(found['open_home_spread'], -4.5)
        view = market_view(found, 'UNC', 'Duke')
        self.assertEqual(view['spread'], {'UNC': 6.0, 'Duke': -6.0})
        self.assertEqual((view['favorite'], view['favorite_spread']), ('Duke', 6.0))
        self.assertAlmostEqual(view['win_probability']['UNC'] + view['win_probability']['Duke'], 1.0)

    def test_a_consensus_row_only_stands_in_when_there_are_no_books(self):
        only = consensus([line('consensus', -3.0, books=9, source='odds_api')])
        self.assertEqual((only['home_spread'], only['books'], only['probability_source']), (-3.0, 9, 'spread'))
        mixed = consensus([line('consensus', -3.0, books=9, source='odds_api'), line('FanDuel', -5.0, source='odds_api')])
        self.assertEqual(mixed['home_spread'], -5.0)
        self.assertIsNone(consensus([]))

    def test_spread_for_either_team(self):
        row = dict(home_team='Duke', away_team='UNC', home_spread=-4.0)
        self.assertEqual((spread_for(row, 'Duke'), spread_for(row, 'UNC'), spread_for(row, 'Elon')), (-4.0, 4.0, None))


class StorageTests(unittest.TestCase):
    def test_refresh_keeps_numbers_and_the_first_opening_line(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Connection(Path(directory) / 'db.sqlite')
            with db.cursor() as cursor:
                cursor.execute(MARKET_SCHEMA_SQL)
            db.commit()
            upsert_lines(db, [line('Draft Kings', -5.0, 150.0, open=-3.0, home_ml=-200, away_ml=170)])
            upsert_lines(db, [line('Draft Kings', -6.0, None, open=-4.0, at='2026-11-30T03:00:00+00:00')], snapshot=True)
            found = lines_for_events(db, ['401'])['401']
            self.assertEqual((found['home_spread'], found['total'], found['open_home_spread']), (-6.0, 150.0, -3.0))
            self.assertEqual(found['probability_source'], 'moneyline')  # The stored moneylines survived the refresh.
            self.assertEqual(lines_for_events(db, ['999']), {})
            with db.cursor() as cursor:
                cursor.execute('SELECT COUNT(*) FROM market_line_snapshots')
                self.assertEqual(cursor.fetchone()[0], 1)
            db.close()

    def test_missing_tables_read_as_no_lines(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Connection(Path(directory) / 'db.sqlite')
            self.assertEqual(lines_for_events(db, ['401']), {})
            db.close()


class AnchorTests(unittest.TestCase):
    PRIORS = {'UNC': dict(median_pts=70, q5=55, q10=58, q25=64, q75=76, q90=82, q95=85),
              'Duke': dict(median_pts=72, q5=57, q10=60, q25=66, q75=78, q90=84, q95=87)}

    def test_medians_move_to_the_market_and_widths_stay(self):
        out = anchor_priors(self.PRIORS, 'UNC', 'Duke', dict(home_team='Duke', away_team='UNC', home_spread=-8.0, total=150.0))
        self.assertEqual((out['UNC']['median_pts'], out['Duke']['median_pts']), (71.0, 79.0))
        self.assertEqual(out['Duke']['q90'] - out['Duke']['median_pts'], 12)
        self.assertTrue(out['UNC']['market_anchored'])
        self.assertEqual(self.PRIORS['UNC']['median_pts'], 70)  # The input is not modified.

    def test_partial_weight_and_missing_lines(self):
        half = anchor_priors(self.PRIORS, 'UNC', 'Duke', dict(home_team='Duke', away_team='UNC', home_spread=-8.0, total=None), 0.5)
        self.assertAlmostEqual(half['Duke']['median_pts'] - half['UNC']['median_pts'], 5.0)  # Halfway from 2 to 8.
        self.assertAlmostEqual(half['Duke']['median_pts'] + half['UNC']['median_pts'], 142.0)  # No total: ours kept.
        self.assertIs(anchor_priors(self.PRIORS, 'UNC', 'Duke', None), self.PRIORS)
        self.assertIs(anchor_priors(self.PRIORS, 'UNC', 'Duke', dict(home_team='Elon', away_team='X', home_spread=-1)), self.PRIORS)


class BudgetTests(unittest.TestCase):
    def test_odds_api_spending_is_pro_rated_across_the_month(self):
        day10 = scraper.OddsBudget(today=date(2026, 11, 10))
        self.assertEqual(day10.allowance(), int(475 * 10 / 30))
        day10.check(used=150, remaining=350, cost=3)
        with self.assertRaises(scraper.BudgetExceeded):
            day10.check(used=157, remaining=343, cost=3)  # Would pass the pro-rated share.
        with self.assertRaises(scraper.BudgetExceeded):
            scraper.OddsBudget(today=date(2026, 11, 30)).check(used=10, remaining=26, cost=3)  # Into the reserve.

    def test_paid_responses_are_reused_on_replay(self):
        with tempfile.TemporaryDirectory() as directory:
            clock = [1000.0]
            cache = scraper.PaidCache(directory, ttl=7200, clock=lambda: clock[0])
            self.assertIsNone(cache.get('odds_api', '/x', {'apiKey': 'secret', 'a': 1}))
            cache.put('odds_api', '/x', {'apiKey': 'secret', 'a': 1}, [1, 2], {'x-requests-used': '7'})
            self.assertEqual(cache.get('odds_api', '/x', {'apiKey': 'other', 'a': 1})['data'], [1, 2])  # Key never in the cache key.
            self.assertNotIn('secret', ''.join(p.read_text() + p.name for p in Path(directory).iterdir()))
            clock[0] += 7201
            self.assertIsNone(cache.get('odds_api', '/x', {'a': 1}))

    def test_a_cached_call_costs_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = scraper.PaidCache(directory)
            cache.put('odds_api', '/sports/x/odds/', {'regions': 'us'}, ['cached'], {'x-requests-used': '20', 'x-requests-remaining': '480'})
            api = scraper.OddsApi(None, None, 'key', dry_run=True, cache=cache)
            with mock.patch.object(scraper, 'get_json', side_effect=AssertionError('no network')):
                self.assertEqual(api.call('/sports/x/odds/', cost=3, regions='us'), ['cached'])
            self.assertEqual((api.used, api.remaining), (20, 480))


INDEX = TeamIndex(['Duke', 'UNC', 'Elon'], catalog=[dict(id='150', name='Duke', nickname='Blue Devils'),
                                                    dict(id='153', name='UNC', nickname='Tar Heels')])
LISTINGS = [dict(source_event_id='401', season='2026-27', game_date='2026-11-30', away_team='UNC', home_team='Duke',
                 scheduled_at=datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc))]


def odds_event(start='2026-12-01T00:00:00Z', home='Duke Blue Devils', away='UNC Tar Heels'):
    book = lambda title, point, total, home_price, away_price: dict(title=title, markets=[
        dict(key='h2h', outcomes=[dict(name=home, price=home_price), dict(name=away, price=away_price)]),
        dict(key='spreads', outcomes=[dict(name=home, price=-110, point=point), dict(name=away, price=-110, point=-point)]),
        dict(key='totals', outcomes=[dict(name='Over', price=-110, point=total), dict(name='Under', price=-110, point=total)])])
    return dict(commence_time=start, home_team=home, away_team=away,
                bookmakers=[book('DraftKings', -5.5, 150.5, -230, 190), book('FanDuel', -6.5, 151.5, -250, 205)])


class OddsApiTests(unittest.TestCase):
    def test_events_match_listings_and_get_a_consensus(self):
        rows, unmatched = scraper.odds_rows([odds_event()], LISTINGS, INDEX, captured='2026-11-30T15:00:00+00:00')
        self.assertEqual(unmatched, [])
        self.assertEqual(sorted(r['provider'] for r in rows), ['DraftKings', 'FanDuel', 'consensus'])
        both = next(r for r in rows if r['provider'] == 'consensus')
        self.assertEqual((both['espn_event_id'], both['home_team'], both['home_spread'], both['total'], both['books']),
                         ('401', 'Duke', -6.0, 151.0, 2))
        self.assertLess(both['home_moneyline'], -200)

    def test_started_games_are_never_stored_as_pregame_lines(self):
        rows, _ = scraper.odds_rows([odds_event(start='2026-11-30T14:00:00Z')], LISTINGS, INDEX, captured='2026-11-30T15:00:00+00:00')
        self.assertEqual(rows, [])

    def test_unknown_or_ambiguous_games_are_not_matched(self):
        _, unmatched = scraper.odds_rows([odds_event(home='Gonzaga Bulldogs')], LISTINGS, INDEX, captured='2026-11-30T15:00:00+00:00')
        self.assertEqual(len(unmatched), 1)
        doubled = LISTINGS + [dict(LISTINGS[0], source_event_id='402')]
        _, unmatched = scraper.odds_rows([odds_event()], doubled, INDEX, captured='2026-11-30T15:00:00+00:00')
        self.assertEqual(len(unmatched), 1)
        far = [dict(LISTINGS[0], scheduled_at=datetime(2026, 12, 1, 20, tzinfo=timezone.utc))]
        _, unmatched = scraper.odds_rows([odds_event()], far, INDEX, captured='2026-11-30T15:00:00+00:00')
        self.assertEqual(len(unmatched), 1)


class CbbdTests(unittest.TestCase):
    def test_lines_join_to_espn_events(self):
        games = [dict(id=1, sourceId='401', startDate='2026-12-01T02:30:00.000Z'), dict(id=2, sourceId=None, startDate='2026-12-01T00:00:00.000Z')]
        lines = [dict(gameId=1, homeTeam='Duke', awayTeam='North Carolina', homeConference='ACC', awayConference='ACC',
                      lines=[dict(provider='ESPN BET', spread=-4.5, overUnder=150, spreadOpen=-3, overUnderOpen=148,
                                  homeMoneyline=-190, awayMoneyline=160)]),
                 dict(gameId=2, homeTeam='Duke', awayTeam='Elon', lines=[dict(provider='x', spread=-20)]),
                 dict(gameId=1, homeTeam='Duke', awayTeam='Nowhere', homeConference='ACC', awayConference='X', lines=[dict(provider='y', spread=1)])]
        index = TeamIndex(['Duke', 'UNC'], [dict(source_name='North Carolina', canonical_name='UNC')])
        rows, unknown = scraper.cbbd_rows(games, lines, index, '2026-27')
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['espn_event_id'], rows[0]['away_team'], rows[0]['home_spread'], rows[0]['open_home_spread'],
                          rows[0]['game_date']), ('401', 'UNC', -4.5, -3.0, '2026-11-30'))  # 9:30pm Eastern on the 30th.
        self.assertEqual(unknown, ['Nowhere'])

    def test_paging_follows_the_cap_and_refuses_to_stall(self):
        api = scraper.Cbbd(None, None, 'key', dry_run=True, cache=scraper.PaidCache(tempfile.mkdtemp()))
        page = lambda start, size: [dict(id=start + i, startDate=f'2026-11-{10 + (start + i) // 2000:02d}T00:00:00Z') for i in range(size)]
        pages = iter([page(0, 3000), page(3000, 1200)])
        with mock.patch.object(api, 'call', side_effect=lambda path, **params: next(pages)):
            self.assertEqual(len(api.paged('/games', '2026-27')), 4200)
        with mock.patch.object(api, 'call', return_value=page(0, 3000)):
            with self.assertRaises(SourceError):
                api.paged('/games', '2026-27')

    def test_the_reserve_stops_calls(self):
        api = scraper.Cbbd(None, None, 'key', dry_run=True, cache=scraper.PaidCache(tempfile.mkdtemp()))
        api.remaining = 50
        with self.assertRaises(scraper.BudgetExceeded):
            api.call('/lines', season=2027)


class EspnScoreboardTests(unittest.TestCase):
    ODDS = [dict(provider=dict(name='Draft Kings', displayName='Draft Kings'), spread=-44.5, overUnder=138.5,
                 moneyline=dict(home=dict(close=dict(odds='-155')), away=dict(close=dict(odds='+130'))),
                 pointSpread=dict(home=dict(open=dict(line='-43.5'))), total=dict(over=dict(open=dict(line='o137.5'))))]

    def test_parses_current_and_opening_numbers(self):
        odds = parse_odds(self.ODDS)
        self.assertEqual((odds['provider'], odds['home_spread'], odds['total'], odds['home_moneyline'], odds['away_moneyline'],
                          odds['open_home_spread'], odds['open_total']), ('Draft Kings', -44.5, 138.5, -155, 130, -43.5, 137.5))
        self.assertIsNone(parse_odds([dict(provider={}, details='OFF')]))

    def test_rows_keep_espns_orientation_and_only_pregame_lines(self):
        event = dict(source_event_id='401', away_names=['Rider'], home_names=['UConn'], odds=parse_odds(self.ODDS),
                     status_state='pre', scheduled_at='2026-11-30T23:30Z', venue_city='Storrs', venue_state='CT',
                     venue_id='1956', venue_name='Gampel', neutral_site=False, attendance=None)
        stored = dict(season='2026-27', date='2026-11-30', away_team='UConn', home_team='Rider')  # Our listing is reversed.
        market, site = espn_side_rows(event, stored, {}, '2026-11-30T12:00:00+00:00')
        self.assertEqual((market['home_team'], market['away_team'], market['home_spread']), ('UConn', 'Rider', -44.5))
        self.assertEqual((site['city'], site['state']), ('Storrs', 'CT'))
        market, _ = espn_side_rows(dict(event, status_state='in'), stored, {}, 'now')
        self.assertIsNone(market)


class TitleBoardTests(unittest.TestCase):
    def test_each_source_is_scaled_to_the_field_and_compared_a_week_back(self):
        rows = [dict(source='kalshi', team='Duke', probability=0.21, captured_on='2026-11-29'),
                dict(source='kalshi', team='UNC', probability=0.84, captured_on='2026-11-29'),
                dict(source='kalshi', team='Duke', probability=0.10, captured_on='2026-11-22'),
                dict(source='kalshi', team='UNC', probability=0.90, captured_on='2026-11-22'),
                dict(source='odds_api', team='Duke', probability=0.30, captured_on='2026-11-29'),
                dict(source='odds_api', team='UNC', probability=0.70, captured_on='2026-11-29'),
                dict(source='kalshi', team='Duke', probability=0.99, captured_on='2026-12-05')]  # After the cutoff.
        board = title_board(rows, '2026-11-29')
        duke = next(r for r in board['rows'] if r['team'] == 'Duke')
        self.assertAlmostEqual(duke['by_source']['kalshi'], 0.2)
        self.assertAlmostEqual(duke['probability'], 0.25)
        self.assertAlmostEqual(duke['change'], 0.1)  # Kalshi only: the sportsbooks have no week-old snapshot.
        self.assertEqual(board['sources']['kalshi'], dict(date='2026-11-29', compared_to='2026-11-22'))
        self.assertEqual(board['rows'][0]['team'], 'UNC')


if __name__ == '__main__':
    unittest.main()
