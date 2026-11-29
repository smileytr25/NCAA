import unittest

from modeling.win_probability import away_win_probability, elapsed_seconds, score_changes, win_probability_series

EVEN = dict(median_pts=70, q5=50, q10=55, q25=62, q75=78, q90=85, q95=90)


def play(period, seconds, away, home, text='', made=False):
    return dict(period=period, seconds=seconds, away=away, home=home, text=text, made=made)


class WinProbabilityTests(unittest.TestCase):
    def test_clock_counts_halves_and_overtimes(self):
        self.assertEqual(elapsed_seconds(1, 1200), 0)
        self.assertEqual(elapsed_seconds(2, 1200), 1200)
        self.assertEqual(elapsed_seconds(2, 0), 2400)
        self.assertEqual(elapsed_seconds(4, 0), 3000)

    def test_even_teams_start_even_and_a_lead_matters_more_late(self):
        self.assertAlmostEqual(away_win_probability(EVEN, EVEN, 0, 0, 0, 1), 0.5, places=6)
        early = away_win_probability(EVEN, EVEN, 6, 0, 300, 1)
        late = away_win_probability(EVEN, EVEN, 66, 60, 2280, 2)
        self.assertGreater(early, 0.5)
        self.assertGreater(late, early)
        self.assertLess(late, 0.99)

    def test_end_of_regulation_tie_is_a_coin_flip_and_a_final_is_certain(self):
        self.assertAlmostEqual(away_win_probability(EVEN, EVEN, 70, 70, 2400, 2), 0.5, places=6)
        self.assertEqual(away_win_probability(EVEN, EVEN, 71, 70, 2400, 2), 1.0)

    def test_score_changes_skip_non_scoring_plays_and_orient_sides(self):
        plays = [play(1, 1180, 0, 0, 'jump ball'), play(1, 1150, 0, 2, 'layup'), play(1, 1100, 0, 2, 'miss'),
                 play(1, 1090, 3, 2, 'three')]
        self.assertEqual([(r['elapsed'], r['away'], r['home']) for r in score_changes(plays, True)], [(50, 0, 2), (110, 3, 2)])
        self.assertEqual([(r['away'], r['home']) for r in score_changes(plays, False)], [(2, 0), (2, 3)])

    def test_a_score_logged_on_a_substitution_takes_the_baskets_text(self):
        plays = [play(1, 1000, 0, 2, 'Smith subbing out'), play(1, 1000, 0, 2, 'Jones makes layup', made=True)]
        self.assertEqual(score_changes(plays, True)[0]['text'], 'Jones makes layup')

    def test_series_ends_at_the_final_and_marks_swings(self):
        changes = score_changes([play(1, 600, 10, 8), play(2, 300, 50, 55), play(2, 5, 60, 61, 'go-ahead')], True)
        series = win_probability_series({'A': EVEN, 'B': EVEN}, 'A', 'B', changes, final=True)
        self.assertEqual(series['points'][0]['p'], 0.5)
        self.assertEqual(series['points'][-1], dict(t=2400, p=0.0, a=60, h=61, text='Final'))
        self.assertEqual(series['game_seconds'], 2400)
        self.assertTrue(all(0 < i < len(series['points']) - 1 for i in series['swings']))
        self.assertIsNone(win_probability_series({'A': EVEN}, 'A', 'B', changes))


if __name__ == '__main__':
    unittest.main()
