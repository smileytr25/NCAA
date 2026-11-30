"""The context beside our forecast: signs, comparisons, Pivot's setting note, the model-vs-market grade and routes."""
import unittest
from unittest.mock import MagicMock, patch

import api
from utility.game_context import compare, model_numbers, setting_items
from utility.model_evaluation import market_summary
from utility.pivot_live import setting_comment

PREDICTION = {'UNC': dict(median_pts=70, q10=58, q90=82), 'Duke': dict(median_pts=76, q10=64, q90=88)}


class NumbersTests(unittest.TestCase):
    def test_model_numbers_are_the_away_teams_line(self):
        numbers = model_numbers(PREDICTION, 'UNC', 'Duke')
        self.assertEqual((numbers['spread'], numbers['total']), (6.0, 146.0))  # UNC +6: Duke favored.
        self.assertLess(numbers['win_probability'], 0.5)
        simulated = model_numbers(PREDICTION, 'UNC', 'Duke', {'win_probability': {'UNC': {'p50': 0.31}}})
        self.assertEqual(simulated['win_probability'], 0.31)
        self.assertIsNone(model_numbers({'UNC': {}}, 'UNC', 'Duke'))

    def test_compare_is_model_minus_market(self):
        market = dict(spread={'UNC': 3.0}, total=150.0, win_probability={'UNC': 0.4})
        edge = compare(dict(spread=6.0, total=146.0, win_probability=0.3), market, 'UNC')
        self.assertEqual(edge, dict(spread_edge=3.0, total_edge=-4.0, probability_edge=-0.1))
        self.assertIsNone(compare(None, market, 'UNC'))


class SettingTests(unittest.TestCase):
    def test_the_setting_note_reads_line_trip_and_whistle(self):
        context = dict(market=dict(away_spread=-5.5, total=159.5), model=dict(spread=2.1), torvik=dict(spread=-3.5, total=160.7),
                       travel=dict(elevation_ft=7164, teams={
                           'Louisville': dict(miles=1616, time_zones=-3, days_rest=1, at_home=False),
                           'Creighton': dict(miles=20, time_zones=0, days_rest=4, games_last_7=1, at_home=True)}),
                       officials=dict(crew_fouls_above_average=2.1))
        items = setting_items(context, 'Louisville', 'Creighton')
        self.assertEqual(items[0], 'The market has Louisville -5.5, total 159.5; Courtside has Creighton -2.1 and T-Rank Louisville -3.5.')
        self.assertEqual(items[1], 'Louisville plays 1,616 miles from home, 3 time zones west, on the second of back-to-back days.')
        self.assertEqual(items[2], 'The floor sits at 7,164 feet.')
        self.assertIn('2.1 more fouls', items[3])
        self.assertEqual(len(items), 4)  # Creighton at home with rest: nothing to say.
        self.assertEqual(setting_items(None, 'A', 'B'), [])
        comment = setting_comment(items)
        self.assertEqual((comment['kind'], comment['side'], comment['pregame'], comment['items']), ('setting', None, True, items))


class MarketGradeTests(unittest.TestCase):
    def row(self, away, home, model_away, model_home, away_spread, total=None):
        return dict(away_points=away, home_points=home, away_median=model_away, home_median=model_home,
                    market=dict(away_spread=away_spread, total=total))

    def test_errors_against_the_spread_and_totals(self):
        rows = [self.row(80, 70, 75, 70, -3.0, 145),   # Model away by 5, line away by 3: picks away, away won by 10: win.
                self.row(60, 70, 72, 70, -1.0, 140),   # Model away by 2 vs 1: picks away, lost: loss.
                self.row(70, 73, 69, 70, 3.0, 150),    # Model home by 1 vs 3: picks away +3, lost by 3: push.
                self.row(70, 70.5, 70, 70, 0.0)]       # Model equals the line: no pick.
        summary = market_summary(rows)
        self.assertEqual(summary['games'], 4)
        self.assertEqual(summary['against_spread'], dict(wins=1, losses=1, pushes=1, pct=0.5))
        # Game 1's model total equals its 145 line (no pick); game 2 grades 142 under 140 vs 130 (a loss), game 3 139
        # under 150 vs 143 (a win).
        self.assertEqual(summary['totals'], dict(wins=1, losses=1, pushes=0, pct=0.5))
        self.assertAlmostEqual(summary['model_margin_mae'], (5 + 12 + 2 + 0.5) / 4)
        self.assertAlmostEqual(summary['market_margin_mae'], (7 + 11 + 0 + 0.5) / 4)
        self.assertEqual(market_summary([dict(market=None)]), dict(games=0))


GAME = dict(gameid='g1', date='2026-11-28', away_team='Louisville', home_team='Creighton', espn_status_state='post')


class RouteTests(unittest.TestCase):
    def test_context_route_returns_every_part(self):
        context = dict(espn_event_id='401', market=None, model=None, torvik=None, kalshi=None, travel=None, officials=None,
                       model_vs_market=None)
        with patch.object(api, '_espn_game_row', return_value=dict(GAME)), \
             patch.object(api, '_pregame_forecast', return_value=(PREDICTION, {})), \
             patch.object(api, 'get_db_connection', return_value=MagicMock()), \
             patch('utility.game_context.game_context', return_value=context) as built:
            body = api.app.test_client().get('/api/games/g1/context').get_json()
        self.assertEqual((body['away_team'], body['espn_event_id'], body['live']), ('Louisville', '401', False))
        self.assertEqual(built.call_args.kwargs['live'], False)
        with patch.object(api, '_espn_game_row', return_value=None):
            self.assertEqual(api.app.test_client().get('/api/games/zz/context').status_code, 404)

    def test_rankings_and_title_odds_answer_before_their_tables_exist(self):
        with patch.object(api, '_query', return_value={'ready': None}):
            client = api.app.test_client()
            self.assertEqual(client.get('/api/rankings?source=trank').get_json()['rows'], [])
            self.assertEqual(client.get('/api/market/title-odds').get_json()['rows'], [])
        self.assertEqual(api.app.test_client().get('/api/rankings?source=nope').status_code, 400)


if __name__ == '__main__':
    unittest.main()
