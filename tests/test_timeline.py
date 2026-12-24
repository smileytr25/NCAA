import unittest
from datetime import date

from utility.timeline import captured_day, timeline


class TimelineTests(unittest.TestCase):
    def test_phoenix_midnight(self):
        self.assertEqual(captured_day("2026-12-13 02:37:40"), "2026-12-12")

    def test_historical_archives(self):
        def query(sql, args):
            self.assertNotIn("display_schedule", sql)
            if "model_prediction_archive" in sql:
                return [dict(gameid=str(i), date="2026-12-14", away_team="A", home_team="B",
                             captured_at=f"2026-12-{day}T12:00:00Z", prediction_json={"data_through": through})
                        for i, (day, through) in enumerate([(12, "2026-12-11"), (13, "2026-12-11"), (12, "2026-12-13")])]
            if "bracket_simulations" in sql:
                return [dict(updated_at="2026-12-13T13:00:00Z", projection_json={"season": "2026-27"})]
            return []

        data = timeline(query, None, date(2026, 12, 12), date(2026, 12, 15))
        self.assertEqual([g["gameid"] for g in data["scheduled"]], ["0"])
        self.assertIsNone(data["archive"])

    def test_title_history_compares_new_leader_to_entire_prior_field(self):
        from utility.timeline import title_history
        captures = [
            dict(team=team, probability=weight, source="kalshi",
                 captured_on=f"2026-12-0{day}", captured_at=f"2026-12-0{day}T12:00:00Z")
            for day in (1, 2) for team, weight in zip("ABCDEF", [6, 5, 4, 3, 2, 1 if day == 1 else 10])
        ]
        captures.append(dict(captures[0], team="Late", captured_at="2026-12-03T09:00:00Z"))

        def query(sql, args):
            return [{"ready": True}] if "to_regclass" in sql else captures

        history = title_history(query, "2026-27", date(2026, 12, 2))
        self.assertEqual(len(history), 2)
        self.assertEqual(len(history[0]["rows"]), 5)
        self.assertIsNone(history[0]["rows"][0]["change"])
        leader = history[1]["rows"][0]
        self.assertEqual(leader["team"], "F")
        self.assertAlmostEqual(leader["change"], 10 / 30 - 1 / 21)

    def test_matchup_forecasts_use_cutoff_and_venue(self):
        from utility.timeline import attach_predictions
        games = [dict(date=f"2027-01-0{i}", away_team="A", home_team="B") for i in (1, 2)]
        ratings = [dict(team=t, net_rating=10, tempo=70) for t in "AB"]

        def query(sql, args):
            if "distribution_metrics" in sql:
                return [dict(team="A", opponent="B", gamedate=g["date"],
                             created_at=f"2026-12-1{i}T13:00:00Z",
                             metrics_json={"win_probability": {"A": {"p50": .7}}})
                        for i, g in enumerate(games, 2)]
            if "game_broadcasts" in sql:
                return [dict(home_team="B", away_team="A")]
            return []

        attach_predictions(query, games, "2026-27", date(2026, 12, 12), ratings)
        self.assertEqual(games[0]["away_chance"], .7)
        self.assertEqual(games[1]["away_chance"], .5)
        self.assertEqual(games[1]["away_margin"], 0)
        self.assertNotIn("away_margin", games[0])
