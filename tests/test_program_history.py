import unittest

from utility.program_history import (coach_history, history_margin, parse_coaches, school_history, team_history,
                                     tournament_wins)


def row(season, school, coach, result=None, wins=None, games=30, since="2015-16", car=(0, 0, 0, 0), name=None):
    return {"season": season, "school_slug": school, "school": name or school.title(), "coach_slug": coach, "coach": coach.title(),
            "since": since, "games": games, "ncaa_result": result, "ncaa_wins": wins,
            "career_ncaa": car[0], "career_sweet_16": car[1], "career_final_four": car[2], "career_titles": car[3]}


PAGE = """<table id="coaches"><thead><tr><th data-stat="coach">Coach</th></tr></thead><tbody>
<tr><th data-stat="coach"><a href="/cbb/coaches/tom-izzo-1.html">Tom Izzo</a></th>
<td data-stat="school"><a href="/cbb/schools/michigan-state/men/2019.html">Michigan State</a></td>
<td data-stat="wins_seas">32</td><td data-stat="losses_seas">7</td><td data-stat="ncaa_seas">Lost National Semifinal</td>
<td data-stat="since">1995-96</td><td data-stat="ncaa_car">22</td><td data-stat="sw16_car">15</td><td data-stat="ff_car">8</td><td data-stat="champ_car">1</td></tr>
<tr class="thead"><th data-stat="coach">Coach</th></tr>
<tr><th data-stat="coach"><a href="/cbb/coaches/someone-1.html">Some One</a></th>
<td data-stat="school"><a href="/cbb/schools/texas-am-corpus-christi/men/2019.html">Texas A&amp;M–Corpus Christi</a></td>
<td data-stat="wins_seas">14</td><td data-stat="losses_seas">18</td><td data-stat="ncaa_seas"></td>
<td data-stat="since">2018-19</td><td data-stat="ncaa_car"></td><td data-stat="sw16_car"></td><td data-stat="ff_car"></td><td data-stat="champ_car"></td></tr>
</tbody></table>"""


class ProgramHistoryTests(unittest.TestCase):
    def test_round_names_follow_the_ncaa_renaming_from_2011_to_2015(self):
        self.assertEqual(tournament_wins("Lost Second Round", 2010), 1)
        self.assertEqual(tournament_wins("Lost Second Round", 2013), 0)    # the round of 64 that year
        self.assertEqual(tournament_wins("Lost Third Round", 2013), 1)
        self.assertEqual(tournament_wins("Lost First Four", 2024), 0)
        self.assertEqual(tournament_wins("Won National Final", 1985), 6)
        self.assertIsNone(tournament_wins("", 2024))
        with self.assertRaises(ValueError):
            tournament_wins("Lost Somewhere", 2024)

    def test_parser_keys_rows_by_stable_slugs_and_skips_repeated_headers(self):
        rows = parse_coaches(PAGE, 2019, min_rows=1)
        self.assertEqual(len(rows), 2)
        izzo, other = rows
        self.assertEqual((izzo["season"], izzo["school_slug"], izzo["coach_slug"]), ("2018-19", "michigan-state", "tom-izzo-1"))
        self.assertEqual((izzo["games"], izzo["ncaa_wins"], izzo["career_final_four"]), (39, 4, 8))
        self.assertEqual(other["school"], "Texas A&M-Corpus Christi")
        self.assertIsNone(other["ncaa_wins"])
        with self.assertRaises(ValueError):
            parse_coaches(PAGE, 2019)                                      # a short page never replaces stored data

    def test_school_history_uses_only_earlier_seasons_and_fades_old_wins(self):
        records = [row("2015-16", "duke", "k", "Lost Regional Semifinal", 2), row("2023-24", "duke", "k", "Lost Regional Final", 3),
                   row("2024-25", "duke", "k", "Lost National Semifinal", 4), row("2025-26", "duke", "k", "Won National Final", 6)]
        before = school_history(records, 2026)["duke"]
        self.assertEqual(before["wins_10"], 9)                              # 2016, 2024 and 2025; not the 2026 title
        self.assertEqual((before["final_fours"], before["titles"]), (1, 0))
        # Last spring's 4 wins count fully, 2024's a bit less, 2016's (9 years back) less than half.
        self.assertAlmostEqual(before["weighted_wins"], 4 + 3 * 0.5 ** (1 / 8) + 2 * 0.5 ** (9 / 8), places=3)
        self.assertNotIn("duke", school_history(records, 2016))            # nothing before its first appearance

    def test_coach_history_takes_the_seasons_own_result_back_out(self):
        records = [row("2024-25", "florida", "golden", "Won National Final", 6, car=(4, 2, 1, 1)),
                   row("2023-24", "florida", "golden", "Lost First Round", 0, car=(3, 2, 0, 0)),
                   row("2024-25", "florida", "interim", games=2)]
        coach = coach_history(records, 2025)["florida"]
        self.assertEqual(coach["coach_slug"], "golden")                     # the coach of record coached the most games
        self.assertEqual((coach["appearances"], coach["sweet_16s"], coach["final_fours"], coach["titles"]), (3, 1, 0, 0))
        self.assertEqual(coach["tournament_wins"], 0)

    def test_team_history_maps_site_names_and_falls_back_to_the_latest_page(self):
        records = [row("2024-25", "connecticut", "hurley", "Lost Second Round", 1, name="UConn")]
        out = team_history(records, 2026, lambda name: {"UConn": "Connecticut"}.get(name, name))
        self.assertEqual(out["Connecticut"]["school"]["wins_10"], 1)
        self.assertEqual(out["Connecticut"]["coach"]["coach"], "Hurley")
        self.assertEqual(history_margin(3.0, 1.0, 0.1), 0.2)
        self.assertEqual(history_margin(3.0, 1.0, None), 0.0)


if __name__ == "__main__":
    unittest.main()
