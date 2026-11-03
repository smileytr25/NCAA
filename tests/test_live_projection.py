import unittest

from modeling.live_projection import game_exposure, live_projection


class LiveProjectionTests(unittest.TestCase):
    def forecast(self, score=10, period=1, clock='19:00'):
        prior = dict(median_pts=70, q5=50, q10=55, q25=62, q75=78, q90=85, q95=90)
        game = dict(away_team='A', home_team='B', away_points=score, home_points=score,
                    score_status='in_progress', espn_status_period=period,
                    espn_status_display_clock=clock)
        metrics = dict(favorite='A', blowout_probability={'margin': 15})
        return live_projection({'A': prior, 'B': prior}, game, metrics)

    def test_clock_handles_halftime_and_multiple_overtimes(self):
        self.assertEqual(game_exposure(1, '0:00'), (.5, .5))
        self.assertEqual(game_exposure(2, '20:00'), (.5, .5))
        self.assertEqual(game_exposure(2, '0:00'), (1, 0))
        self.assertEqual(game_exposure(3, '5:00'), (1, .125))
        self.assertEqual(game_exposure(4, '5:00'), (1.125, .125))
        for period, clock in [(0, '0:00'), (1, '25:00'), (1, '12:99'), (3, '6:00'), (2, None)]:
            self.assertIsNone(game_exposure(period, clock))

    def test_early_scoring_shrinks_toward_pregame_not_400_point_linear_rate(self):
        forecast = self.forecast()
        self.assertGreater(forecast['away_points'], 70)
        self.assertLess(forecast['away_points'], 100)
        self.assertEqual(forecast, self.forecast(), 'forecast must not jitter on repeated requests')

    def test_regulation_finish_collapses_to_observed_scores(self):
        forecast = self.forecast(80, 2, '0:00')
        for key in ['q5', 'q10', 'q25', 'median_pts', 'q75', 'q90', 'q95']:
            self.assertEqual(forecast['prediction']['A'][key], 80)
        self.assertEqual(forecast['away_points'], 80)

    def test_uncertainty_narrows_and_never_projects_less_than_observed(self):
        early = self.forecast(2, 1, '19:00')['prediction']['A']
        late = self.forecast(68, 2, '1:00')['prediction']['A']
        self.assertLess(late['q90'] - late['q10'], early['q90'] - early['q10'])
        self.assertGreaterEqual(late['q5'], 68)
        forecast = self.forecast(70, 3, '4:00')
        self.assertGreater(forecast['away_points'], 70)
        self.assertLess(forecast['away_points'], 85)

    def test_missing_clock_does_not_treat_current_score_as_final(self):
        self.assertIsNone(self.forecast(clock=None))

    def test_symmetric_teams_have_symmetric_win_chances(self):
        result = self.forecast(36, 1, '0:00')
        probs = result['metrics']['win_probability']
        self.assertAlmostEqual(probs['A']['p50'], .5)
        self.assertAlmostEqual(probs['A']['p50'] + probs['B']['p50'], 1)


if __name__ == '__main__':
    unittest.main()
