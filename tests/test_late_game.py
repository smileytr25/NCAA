import unittest

from modeling import late_game
from modeling.win_probability import away_win_probability

FIT = dict(seconds=[5.0, 60.0, 300.0], edge=[0.4, 0.5, 0.5], variance=[2.0, 8.0, 27.0])
PRIOR = dict(median_pts=70, q10=58, q90=82)


class PossessionTests(unittest.TestCase):
    def test_who_has_the_ball_after_each_kind_of_play(self):
        after = late_game.possession_after
        self.assertEqual(after(None, 'JumpShot', 'A makes jumper', True, 'away'), 'home')
        self.assertIsNone(after('away', 'JumpShot', 'A misses jumper', False, 'away'))
        self.assertEqual(after(None, 'Offensive Rebound', '', False, 'away'), 'away')
        self.assertEqual(after(None, 'Defensive Rebound', '', False, 'home'), 'home')
        self.assertEqual(after(None, 'Dead Ball Rebound', '', False, 'home'), 'home')
        self.assertEqual(after('away', 'Lost Ball Turnover', '', False, 'away'), 'home')
        self.assertEqual(after('away', 'Steal', '', False, 'home'), 'home')
        self.assertEqual(after('home', 'PersonalFoul', 'Foul on A', False, 'home'), 'away')
        self.assertEqual(after('home', 'Technical Foul', 'Technical foul on A', False, 'away'), 'home')
        self.assertEqual(after('away', 'MadeFreeThrow', 'A made Free Throw.', True, 'away'), 'home')
        self.assertIsNone(after('away', 'MadeFreeThrow', 'A missed Free Throw.', False, 'away'))
        self.assertEqual(after(None, 'Jumpball', 'Jump Ball won by A', False, 'away'), 'away')
        self.assertEqual(after('home', 'Substitution', 'A subbing in', False, 'away'), 'home')
        self.assertIsNone(after('home', 'End Period', 'End of 2nd half', False, None))


class AdjustTests(unittest.TestCase):
    def test_the_team_with_the_ball_gains_late_and_nothing_changes_early(self):
        self.assertEqual(late_game.adjust(1.0, 30.0, 900, 'away', FIT), (1.0, 30.0))
        self.assertEqual(late_game.adjust(1.0, 30.0, 60, 'home', FIT), (0.5, 8.0))
        self.assertEqual(late_game.adjust(1.0, 30.0, 60, 'loose', FIT), (1.0, 8.0))
        margin, variance = late_game.adjust(0.0, 40.0, 450, 'away', FIT)  # halfway through the blend
        self.assertAlmostEqual(margin, 0.25)

    def test_up_one_with_the_ball_beats_up_one_without_it(self):
        # Away up one, 20 seconds left in the 2nd half.
        args = (PRIOR, PRIOR, 61, 60, 2380, 2)
        plain = away_win_probability(*args)
        with_ball = away_win_probability(*args, ball='away', late=FIT)
        without = away_win_probability(*args, ball='home', late=FIT)
        self.assertGreater(with_ball, plain)
        self.assertLess(without, with_ball)
        self.assertGreater(without, 0.5)
        self.assertEqual(away_win_probability(*args[:5], 1, ball='away', late=FIT), away_win_probability(*args[:5], 1))

    def test_the_fitted_table_ships(self):
        fit = late_game.table()
        self.assertTrue(fit and len(fit['seconds']) == len(fit['edge']) == len(fit['variance']))
        self.assertTrue(all(0.2 < edge < 0.8 for edge in fit['edge']))


if __name__ == '__main__':
    unittest.main()
