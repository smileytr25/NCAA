import unittest

from utility.team_analytics import concentration, factor_profile, four_factors, resilience
from utility.season_transition import build_transition


class TeamAnalyticsTests(unittest.TestCase):
    def test_concentration_uses_totals_and_effective_contributors(self):
        result = concentration([{"player": "A", "pts": 80, "gp": 20}, {"player": "B", "pts": 20, "gp": 1}])[0]
        self.assertEqual(result["top_one"], 80)
        self.assertAlmostEqual(result["effective_contributors"], 1.47)
        self.assertEqual(concentration([])[0]["effective_contributors"], None)
        equal = concentration([{"player": str(i), "pts": 10} for i in range(5)])[0]
        self.assertEqual(equal["effective_contributors"], 5)

    def test_factors_use_opponent_rebounds_and_college_ft_coefficient(self):
        row = {"games": 4, "team_fgm": 30, "team_fg3m": 10, "team_fga": 60,
               "team_ftm": 10, "team_fta": 20, "team_tov": 10, "team_orb": 10, "opponent_drb": 30}
        factors = four_factors(row)
        self.assertEqual(factors["efg"], 58.33)
        self.assertEqual(factors["orb"], 25)
        self.assertEqual(factors["tov"], round(1000 / 79.5, 2))
        self.assertEqual(factors["ftr"], 16.67)
        self.assertIsNone(four_factors({})["efg"])

    def test_radar_inverts_turnovers_and_defense_and_requires_three_games(self):
        def totals(tov):
            return {"games": 4, **{f"{side}_{stat}": value for side in ("team", "opponent")
                for stat, value in {"fgm": 30, "fg3m": 10, "fga": 60, "fta": 20,
                                    "ftm": 10, "tov": tov, "orb": 10, "drb": 30}.items()}}
        low, high = totals(5), totals(15)
        factor = factor_profile(low, [low, high])["factors"][1]
        self.assertEqual(factor["offense_percentile"], 75)
        self.assertEqual(factor["defense_percentile"], 25)
        low["games"] = 2
        self.assertIsNone(factor_profile(low, [high])["factors"][0]["offense_percentile"])

    def test_resilience_uses_chronology_final_margin_and_historical_ap(self):
        def game(day, margin, **extra):
            return {"date": f"2026-01-{day:02}", "gameid": str(day), "opponent": "Other",
                    "team_pts": 70 + margin, "opponent_pts": 70, "location": "home", **extra}
        games = [game(3, 20), game(1, -4), game(2, 3, location="away",
                 historical_team_rank=None, historical_opponent_rank=5), game(4, -21)]
        result = resilience(games)
        self.assertEqual(result["bounce_back"], {"wins": 1, "games": 1, "win_pct": 100})
        self.assertEqual(result["close"]["games"], 2)
        self.assertEqual(result["ranked_underdog"]["wins"], 1)
        self.assertEqual(result["blowout_losses"], 1)
        self.assertIsNone(resilience([])["margin_sd"])

    def test_transition_departing_leader_and_incoming_source_shares(self):
        def roster(name, team):
            return {"player": name, "player_id": name.lower() + "-1", "team": team, "class_year": "JR"}
        old = [roster("Return", "Home"), roster("Leave", "Home"), roster("Transfer", "Away")]
        current = [roster("Return", "Home"), roster("Transfer", "Home")]
        stats = [{"player": name, "team": team, "gp": 10, "pts": pts, "mp": pts, "ast": pts}
                 for name, team, pts in [("Return", "Home", 20), ("Leave", "Home", 80),
                                         ("Transfer", "Away", 60), ("Other", "Away", 40)]]
        result = build_transition("Home", "2026-27", current, old, stats)
        points = result["concentration"][0]
        self.assertEqual(points["departed_top_three_share"], 80)
        self.assertEqual(points["departed_top_three"], 1)
        source = result["transfers"][0]["production_roles"][0]
        self.assertEqual(source["team"], "Away")
        self.assertEqual(source["shares"][0]["share"], 60)
        self.assertEqual(source["shares"][0]["rank"], 1)
        unknown = build_transition("Home", "2026-27", [], old, stats)
        self.assertIsNone(unknown["concentration"][0]["departed_top_three_share"])


if __name__ == "__main__":
    unittest.main()
