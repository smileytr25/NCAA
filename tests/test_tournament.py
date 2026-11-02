import unittest

from utility.tournament import actual_as_of, parse_tournament, simulate_projection
from utility.bracket_projection import build_projection


class TournamentTests(unittest.TestCase):
    def test_simulation_advances_predicted_winners_through_all_67_games(self):
        rankings = [{"team": f"Team {i}", "net_rank": i, "conference": f"C{i % 31}",
                     "through_date": "2026-03-15"} for i in range(1, 366)]
        field = build_projection(rankings, {})
        rank = {row["team"]: row["net_rank"] for row in rankings}
        calls = []
        def predict(a, b):
            calls.append((a, b))
            return 100 - rank[a] / 10, 100 - rank[b] / 10
        result = simulate_projection(field, predict)
        self.assertEqual(len(result["games"]), 67)
        self.assertEqual(len(calls), 67)
        self.assertEqual(result["champion"]["team"], "Team 1")
        for round_number, expected in [(0, 4), (1, 32), (2, 16), (3, 8), (4, 4), (5, 2), (6, 1)]:
            self.assertEqual(sum(game["round"] == round_number for game in result["games"]), expected)
        self.assertNotIn("games", field)

    def test_actual_hides_future_winners_scores_and_box_score_links(self):
        def game(slot, round_number, day, names, scores):
            return {"id": f"{round_number}-{slot}", "region": "East", "round": round_number,
                    "slot": slot, "date": day, "gameid": f"box-{round_number}-{slot}",
                    "scores": dict(zip(names, scores)),
                    "teams": [{"team": name, "seed": 1, "score": score} for name, score in zip(names, scores)]}
        bracket = {"regions": ["East"], "games": [
            game(0, 1, "2026-03-19", ["A", "B"], [70, 80]),
            game(1, 1, "2026-03-20", ["C", "D"], [90, 60]),
            game(0, 2, "2026-03-22", ["B", "C"], [70, 60])]}
        early = actual_as_of(bracket, "2026-03-19")
        second = early["games"][2]
        self.assertEqual([team["team"] for team in second["teams"]], ["B", "TBD"])
        self.assertTrue(all(team["score"] is None for team in second["teams"]))
        self.assertIsNone(second["gameid"])
        self.assertNotIn("scores", second)
        self.assertIsNone(second["source_url"])
        self.assertEqual(early["completed_games"], 1)
        final = actual_as_of(bracket, "2026-03-22")
        self.assertEqual(final["games"][2]["winner"]["team"], "B")
        self.assertEqual(final["games"][2]["gameid"], "box-2-0")

    def test_parser_requires_explicit_complete_regional_brackets(self):
        with self.assertRaises(ValueError):
            parse_tournament("<p>March 19 Duke vs Siena 71-65</p>", "2025-26")
        sections = []
        for region in ("east", "west", "south", "midwest"):
            games = []
            for i in range(8):
                sides = "".join(f'<div><span>{seed}</span><a href="/cbb/schools/{region}-{seed}/men/2026.html">{region}-{seed}</a><a href="/cbb/boxscores/2026-03-19-test.html">{80-seed}</a></div>' for seed in (i+1, 16-i))
                games.append(f"<div>{sides}</div>")
            sections.append(f'<div id="{region}"><div class="round">{"".join(games)}</div></div>')
        result = parse_tournament(f'<div id="brackets">{"".join(sections)}</div>', "2025-26")
        self.assertEqual(len(result["games"]), 32)
        self.assertEqual(result["starts_on"], "2026-03-19")
        self.assertEqual(result["games"][0]["teams"][0]["seed"], 1)


if __name__ == "__main__":
    unittest.main()
