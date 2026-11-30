"""Kalshi game markets: prices, matching our game, and placing the market on the game clock."""
from datetime import date
import unittest

from utility.external_teams import TeamIndex
from utility.kalshi import align, date_code, find_game, market_price, pair_probability


def market(event, team, bid='0.60', ask='0.62', last='0.61'):
    return dict(event_ticker=event, ticker=f'{event}-{team[:4].upper()}', yes_sub_title=team,
                yes_bid_dollars=bid, yes_ask_dollars=ask, last_price_dollars=last)


class PriceTests(unittest.TestCase):
    def test_date_codes(self):
        self.assertEqual(date_code(date(2026, 11, 28)), '26NOV28')
        self.assertEqual(date_code(date(2027, 3, 5)), '27MAR05')

    def test_tight_markets_use_the_mid_and_wide_ones_the_last_trade(self):
        self.assertAlmostEqual(market_price(0.60, 0.62, 0.70), 0.61)
        self.assertEqual(market_price(0.30, 0.60, 0.45), 0.45)
        self.assertIsNone(market_price(None, None, 1.0))
        self.assertIsNone(market_price(0.0, 0.0, None))

    def test_both_sides_are_normalized(self):
        self.assertAlmostEqual(pair_probability(0.66, 0.36), 0.66 / 1.02)
        self.assertEqual(pair_probability(0.7, None), 0.7)
        self.assertAlmostEqual(pair_probability(None, 0.25), 0.75)
        self.assertIsNone(pair_probability(None, None))


class MatchTests(unittest.TestCase):
    INDEX = TeamIndex(['Louisville', 'Creighton', 'UConn', 'Rider'])

    def test_finds_exactly_our_pair_in_either_order(self):
        markets = [market('KX-26NOV28LOUCREI', 'Louisville'), market('KX-26NOV28LOUCREI', 'Creighton'),
                   market('KX-26NOV28RIDCONN', 'Rider'), market('KX-26NOV28RIDCONN', 'UConn')]
        found = find_game(markets, 'Creighton', 'Louisville', self.INDEX)
        self.assertEqual(found['event_ticker'], 'KX-26NOV28LOUCREI')
        self.assertEqual(set(found['tickers']), {'Louisville', 'Creighton'})
        self.assertIsNone(find_game(markets, 'UConn', 'Louisville', self.INDEX))
        doubled = markets + [market('KX-26NOV28LOUCREI2', 'Louisville'), market('KX-26NOV28LOUCREI2', 'Creighton')]
        self.assertIsNone(find_game(doubled, 'Creighton', 'Louisville', self.INDEX))  # A doubleheader is ambiguous.


class AlignTests(unittest.TestCase):
    def test_market_minutes_follow_the_plays_wall_clock(self):
        plays = [dict(wallclock='2026-11-29T01:00:00Z', t=0), dict(wallclock='2026-11-29T01:10:00Z', t=300),
                 dict(wallclock='2026-11-29T01:20:00Z', t=250),  # A stray clock: never runs backward.
                 dict(wallclock='2026-11-29T02:30:00Z', t=2400)]
        base = 1795914000  # 2026-11-29T01:00:00Z
        history = [(base - 600, 0.60), (base - 60, 0.62), (base + 660, 0.70), (base + 1260, 0.75), (base + 5470, 0.99)]  # The last play is at base + 5400.
        points = align(history, plays, lambda play: play['t'])
        self.assertEqual(points[0], dict(t=0, p=0.62))  # The last pregame price.
        self.assertEqual(points[1], dict(t=300, p=0.70))
        self.assertEqual(points[2], dict(t=300, p=0.75))
        self.assertEqual(len(points), 3)  # Nothing after the final play.
        self.assertEqual(align([], plays, lambda play: play['t']), [])


if __name__ == '__main__':
    unittest.main()
