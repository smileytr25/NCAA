from datetime import date
import json
import unittest
from unittest.mock import MagicMock, patch

import pandas as pd

from modeling.kenpom_prior import eligible_snapshot, estimate_kenpom
from modeling.game_prediction import get_or_create_prediction, MODEL_VERSION, PREDICTION_CACHE_VERSION


def rankings():
    return pd.DataFrame([
        dict(team=name, season='2026-27', ranking_date='2026-11-01', off_rating=o, def_rating=d, tempo=t)
        for name, o, d, t in [('Strong', 125, 92, 72), ('Average', 108, 108, 68),
                            ('Weak', 95, 119, 64), ('Fast', 120, 110, 77)]])


class KenPomPriorTests(unittest.TestCase):
    def test_state_abbreviation_requires_an_exact_known_school(self):
        from modeling.data import load_pregame_kenpom
        rows = rankings().iloc[:2].copy()
        rows['team'] = ['Ohio St.', 'Unknown St.']
        connection = MagicMock()
        connection.cursor.return_value.__enter__.return_value.fetchall.return_value = [('Ohio State',)]
        with patch('modeling.data.pd.read_sql_query', return_value=rows), \
                patch('scraper.roster_scraper.team_resolver', return_value=lambda name: name):
            result = load_pregame_kenpom(connection, '2026-11-02')
        self.assertEqual(result.team.tolist(), ['Ohio State', 'Unknown St.'])

    def test_neutral_forecasts_vary_by_strength_and_pace(self):
        empty = pd.DataFrame()
        first = estimate_kenpom('Strong', 'Average', '2026-11-02', 'neutral', rankings(), empty)
        second = estimate_kenpom('Average', 'Weak', '2026-11-02', 'neutral', rankings(), empty)
        fast = estimate_kenpom('Strong', 'Fast', '2026-11-02', 'neutral', rankings(), empty)
        self.assertGreater(first['Strong']['median_pts'], first['Average']['median_pts'])
        self.assertGreater(second['Average']['median_pts'], second['Weak']['median_pts'])
        self.assertNotEqual(first['Strong']['median_pts'], second['Average']['median_pts'])
        self.assertGreater(fast['expected_possessions'], first['expected_possessions'])
        self.assertEqual(first['home_court_margin'], 0)
        self.assertEqual(first['data_through'], '2026-11-01')

    def test_neutral_orientation_does_not_change_strength(self):
        a = estimate_kenpom('Strong', 'Average', '2026-11-02', 'neutral', rankings(), pd.DataFrame())
        b = estimate_kenpom('Average', 'Strong', '2026-11-02', 'neutral', rankings(), pd.DataFrame())
        self.assertEqual(a['Strong']['median_pts'], b['Strong']['median_pts'])
        home = estimate_kenpom('Strong', 'Average', '2026-11-02', 'home', rankings(), pd.DataFrame())
        self.assertEqual(home['Strong']['median_pts'] - a['Strong']['median_pts'], 1.5)

    def test_game_day_future_and_previous_season_rankings_are_excluded(self):
        future = rankings().assign(ranking_date='2026-11-02', off_rating=999)
        previous = rankings().assign(season='2025-26')
        source = pd.concat([rankings(), future, previous], ignore_index=True)
        self.assertEqual(len(eligible_snapshot(source, date(2026, 11, 2))), 4)
        self.assertLess(eligible_snapshot(source, '2026-11-02').off_rating.max(), 999)
        self.assertTrue(eligible_snapshot(future, '2026-11-02').empty)

    def test_one_new_season_game_no_longer_forces_generic_fallback(self):
        history = pd.DataFrame([dict(season='2026-27', date='2026-11-01', gameid='other',
                                     team='Other', opponent='Elsewhere', team_pts=70)])
        connection = MagicMock()
        cursor = connection.cursor.return_value.__enter__.return_value
        # Simulate the old generic cache, which must not be reused.
        cursor.fetchone.return_value = (json.dumps(dict(model_version=MODEL_VERSION,
                                                       data_through='2026-11-01')),)
        with patch('scraper.roster_scraper.team_resolver', return_value=lambda x: x), \
                patch('modeling.game_prediction.get_team_pts_prediction') as trained:
            result = get_or_create_prediction('Strong', 'Weak', '2026-11-02', 'neutral',
                                              connection, history, pd.DataFrame(), kenpom_rankings=rankings())
        self.assertEqual(result['method'], 'kenpom_prior')
        self.assertEqual(result['prediction_version'], PREDICTION_CACHE_VERSION)
        self.assertEqual(result['current_season_games'], {'Strong': 0, 'Weak': 0})
        self.assertGreater(result['Strong']['median_pts'] - result['Weak']['median_pts'], 10)
        trained.assert_not_called()
        connection.commit.assert_called_once()
        cached = json.dumps(result)
        cursor.fetchone.return_value = (cached,)
        with patch('scraper.roster_scraper.team_resolver', return_value=lambda x: x), \
                patch('modeling.kenpom_prior.estimate_kenpom') as recompute:
            repeated = get_or_create_prediction('Strong', 'Weak', '2026-11-02', 'neutral',
                                                connection, history, pd.DataFrame(), kenpom_rankings=rankings())
        self.assertEqual(result, repeated)
        recompute.assert_not_called()
        corrected = rankings()
        corrected.loc[corrected.team == 'Strong', 'off_rating'] += 10
        with patch('scraper.roster_scraper.team_resolver', return_value=lambda x: x):
            refreshed = get_or_create_prediction('Strong', 'Weak', '2026-11-02', 'neutral',
                                                 connection, history, pd.DataFrame(), kenpom_rankings=corrected)
        self.assertGreater(refreshed['Strong']['median_pts'], repeated['Strong']['median_pts'])

    def test_sufficient_current_season_history_keeps_normal_model_path(self):
        history = pd.DataFrame([dict(season='2026-27', date=f'2026-10-{28+i}', gameid=str(i),
                                     team=team, opponent=other, team_pts=75)
                                for i in range(3) for team, other in [('Strong', 'Weak'), ('Weak', 'Strong')]])
        connection = MagicMock()
        connection.cursor.return_value.__enter__.return_value.fetchone.return_value = None
        def dist(mean):
            return dict(median_pts=mean, q5=mean-20, q10=mean-15, q25=mean-8,
                        q75=mean+8, q90=mean+15, q95=mean+20)
        with patch('scraper.roster_scraper.team_resolver', return_value=lambda x: x), \
                patch('modeling.game_prediction.get_team_pts_prediction', return_value=(dist(85), dist(65))) as trained, \
                patch('modeling.kenpom_prior.estimate_kenpom') as prior:
            result = get_or_create_prediction('Strong', 'Weak', '2026-11-02', 'neutral',
                                              connection, history, pd.DataFrame(), kenpom_rankings=rankings())
        self.assertEqual(result['method'], 'trained_model')
        self.assertEqual(result['current_season_games'], {'Strong': 3, 'Weak': 3})
        trained.assert_called_once()
        prior.assert_not_called()


if __name__ == '__main__':
    unittest.main()
