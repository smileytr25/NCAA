import unittest
from unittest.mock import patch

from utility.tournament import combined_upset_pick


class CombinedBracketPickTests(unittest.TestCase):
    def test_configured_override_requires_both_limits(self):
        with patch.dict('utility.tournament.UPSET_SETTINGS', {(6, 11): {'min_win_probability': 0.42, 'max_point_deficit': 2.0}}):
            self.assertTrue(combined_upset_pick(0.42, -2.0))
            self.assertFalse(combined_upset_pick(0.419, -2.0))
            self.assertFalse(combined_upset_pick(0.42, -2.01))

    def test_score_favorite_advances_when_probability_is_close(self):
        self.assertTrue(combined_upset_pick(0.42, 2))

    def test_agreement_for_higher_seed_does_not_become_an_upset(self):
        self.assertFalse(combined_upset_pick(0.36, -4))

    def test_points_alone_do_not_override_strong_probability(self):
        self.assertFalse(combined_upset_pick(0.25, 1))

    def test_lower_seed_probability_favorite_can_advance(self):
        self.assertTrue(combined_upset_pick(0.64, 3))
