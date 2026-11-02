from datetime import date
import unittest
from scraper.schedule_scraper import parse_day_schedule


class ScheduleParserTests(unittest.TestCase):
    def game(self, away, home):
        return f'''<div class="game_summaries"><div class="game_summary gender-m">
        <table class="teams"><tbody><tr><td>{away}</td><td class="right"></td></tr>
        <tr><td>{home}</td><td class="right">7:00p</td></tr>
        <tr><td class="desc">Men's</td></tr></tbody></table></div></div>'''

    def test_empty_logo_anchor_does_not_hide_team(self):
        rows = parse_day_schedule(self.game('<a><img src="logo.png"></a><a>Indiana University Kokomo</a>',
                                            '<span class="pollrank">(12)</span><a href="/school">Evansville</a>'), date(2026, 11, 2))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][3:5], ('Indiana University Kokomo', 'Evansville'))
        self.assertEqual(rows[0][-1], 12)
        self.assertEqual(rows[1][3:5], ('Evansville', 'Indiana University Kokomo'))
        self.assertIn('Indiana University Kokomo-vs-Evansville', rows[0][1])

    def test_plain_text_opponent_is_preserved(self):
        rows = parse_day_schedule(self.game('Southeastern Baptist', '<a href="/school">West Florida</a>'), date(2026, 11, 2))
        self.assertEqual(rows[0][3], 'Southeastern Baptist')

    def test_missing_names_are_rejected(self):
        with self.assertWarnsRegex(UserWarning, 'Skipping incomplete schedule'):
            rows = parse_day_schedule(self.game('<a></a>', '<a>West Florida</a>'), date(2026, 11, 2))
        self.assertEqual(rows, [])


if __name__ == '__main__':
    unittest.main()
