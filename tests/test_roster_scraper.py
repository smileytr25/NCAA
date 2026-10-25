import unittest

from scraper.roster_scraper import parse_roster, parse_schools, season_end_year
from utility.rosters import photo_url


ROSTER = """<table id="roster"><tbody>
<tr><th data-stat="player" data-append-csv="isaiah-brown-2">
<a href="/cbb/players/isaiah-brown-2.html">Isaiah Brown</a></th>
<td data-stat="number">00</td><td data-stat="class">JR</td>
<td data-stat="height">6-4</td><td data-stat="weight">195</td>
<td data-stat="hometown">Not collected</td></tr>
<tr><th data-stat="player"><a href="/cbb/players/ace-glass-lll-1.html">Ace Glass III</a></th>
<td data-stat="number">0</td><td data-stat="class">FR</td>
<td data-stat="height">6-5</td><td data-stat="weight"></td></tr>
</tbody></table>"""


class RosterParserTests(unittest.TestCase):
    def test_exact_ids_numbers_and_missing_values(self):
        rows = parse_roster(ROSTER, "2026-27", "Florida")
        self.assertEqual(rows[0], ("2026-27", "Florida", "Isaiah Brown", "isaiah-brown-2", "00", "JR", "6-4", 195))
        self.assertEqual(rows[1][3:5], ("ace-glass-lll-1", "0"))
        self.assertIsNone(rows[1][-1])
        self.assertTrue(photo_url(rows[1][3]).endswith("/ace-glass-lll-1.jpg"))

    def test_commented_roster(self):
        self.assertEqual(len(parse_roster(f"<!--{ROSTER}-->", "2026-27", "Florida")), 2)

    def test_missing_table_or_empty_roster_is_rejected(self):
        for html in ("<html>Access denied</html>", '<table id="roster"><tbody></tbody></table>'):
            with self.subTest(html=html), self.assertRaises(ValueError):
                parse_roster(html, "2026-27", "Florida")

    def test_duplicate_player_ids_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate roster ID"):
            parse_roster(ROSTER.replace("ace-glass-lll-1", "isaiah-brown-2"), "2026-27", "Florida")

    def test_school_discovery_is_season_and_gender_specific(self):
        html = '''<table id="basic_school_stats">
            <a href="/cbb/schools/florida/men/2027.html">Florida</a>
            <a href="/cbb/schools/florida/women/2027.html">Florida</a>
            <a href="/cbb/schools/florida/men/2026.html">Florida</a>
        </table>'''
        self.assertEqual(list(parse_schools(html, 2027)), ["florida"])

    def test_invalid_seasons_and_ids_are_rejected(self):
        self.assertEqual(season_end_year("2026-27"), 2027)
        for season in ("2026-28", "26-27", "2026-2027"):
            with self.subTest(season=season), self.assertRaises(ValueError):
                season_end_year(season)
        with self.assertRaises(ValueError):
            photo_url("../wrong-id")


if __name__ == "__main__":
    unittest.main()
