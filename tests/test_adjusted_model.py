import unittest

import pandas as pd

from modeling.adjusted_efficiency import AdjustedEfficiencyModel
from modeling.game_prediction import build_pregame_features
from modeling.model_development import build_features


def schedule():
    ratings = {"Strong A": (12, -12), "Strong B": (10, -10), "Strong C": (8, -8),
               "Small": (0, 0), "Weak A": (-15, 15), "Weak B": (-12, 12)}
    pairs = [("Strong A", "Strong B"), ("Strong A", "Strong C"), ("Strong B", "Strong C"),
             ("Small", "Weak A"), ("Small", "Weak B"), ("Weak A", "Weak B")]*8
    pairs += [("Strong B", "Weak A"), ("Strong C", "Weak B")]*4
    rows = []
    for i, (a, b) in enumerate(pairs):
        day = pd.Timestamp("2025-11-01") + pd.Timedelta(days=i)
        for team, opponent in ((a, b), (b, a)):
            offense, _ = ratings[team]
            _, defense = ratings[opponent]
            pts = (100 + offense + defense) * .7
            opp_pts = (100 + ratings[opponent][0] + ratings[team][1]) * .7
            rows.append({"team": team, "opponent": opponent, "season": "2025-26", "gameid": str(i),
                         "date": day, "location": "neutral", "opponent_location": "neutral",
                         "team_pts": pts, "opponent_pts": opp_pts,
                         "team_poss": 70.0, "opponent_poss": 70.0,
                         "team_ortg": pts / .7, "team_drtg": opp_pts / .7})
    return pd.DataFrame(rows)


class AdjustedModelTests(unittest.TestCase):
    def test_schedule_strength_corrects_inflated_raw_scoring(self):
        history = schedule()
        raw = history.groupby("team").team_pts.mean()
        self.assertGreater(raw["Small"], raw["Strong A"])
        model = AdjustedEfficiencyModel(history)
        result = model.estimate("Strong A", "Small")
        self.assertGreater(result["Strong A"]["median_pts"], result["Small"]["median_pts"])
        self.assertGreater(model.ratings("Strong A")["schedule_strength"], model.ratings("Small")["schedule_strength"])

    def test_three_point_luck_discounts_a_hot_shooting_night(self):
        # Every game: 20 threes attempted at a 33% rate, except one night Small hits 15 of 20 against Weak A.
        history = schedule()
        history["team_fg3a"], history["team_fg3m"] = 20, 6.6
        hot = (history.team == "Small") & (history.opponent == "Weak A") & (history.gameid == "3")
        history.loc[hot, "team_fg3m"] = 15
        history.loc[hot, "team_pts"] += 3 * (15 - 6.6)
        plain = AdjustedEfficiencyModel(history).ratings("Small")["adjusted_offense"]
        discounted = AdjustedEfficiencyModel(history, three_point_luck=0.5).ratings("Small")["adjusted_offense"]
        self.assertLess(discounted, plain)
        # Without shot data the setting is a no-op.
        bare = history.drop(columns=["team_fg3a", "team_fg3m"])
        self.assertEqual(AdjustedEfficiencyModel(bare, three_point_luck=0.5).ratings("Small"), AdjustedEfficiencyModel(bare).ratings("Small"))

    def test_home_away_and_neutral_are_symmetric(self):
        model = AdjustedEfficiencyModel(schedule())
        margins = {}
        for location in ("home", "neutral", "away"):
            result = model.estimate("Strong A", "Small", location)
            margins[location] = result["Strong A"]["median_pts"] - result["Small"]["median_pts"]
        self.assertGreater(margins["home"], margins["neutral"])
        self.assertGreater(margins["neutral"], margins["away"])
        self.assertAlmostEqual(margins["home"] - margins["neutral"], margins["neutral"] - margins["away"], places=1)

    def test_incomplete_possessions_and_bad_derived_ratings_do_not_explode(self):
        history = schedule()
        expected = AdjustedEfficiencyModel(history).estimate("Strong A", "Small")
        history.loc[0, "team_poss"] = .1
        history.loc[0, "team_ortg"] = 90000
        result = AdjustedEfficiencyModel(history).estimate("Strong A", "Small")
        self.assertEqual(result["Strong A"]["median_pts"], expected["Strong A"]["median_pts"])

    def test_future_games_and_future_net_do_not_enter_pregame_features(self):
        history = schedule()
        day = "2025-12-01"
        rankings = pd.DataFrame([{"team": "Strong A", "net_rank": 1, "source_through_date": "2026-04-06"}])
        before = build_pregame_features(history, "Strong A", "Small", day, "neutral", rankings)
        changed = history.copy()
        changed.loc[changed.date >= day, ["team_pts", "team_ortg"]] = 10000
        after = build_pregame_features(changed, "Strong A", "Small", day, "neutral", rankings)
        pd.testing.assert_frame_equal(before, after)
        self.assertEqual(before.iloc[0].team_net_rank, 200)
        self.assertEqual(before.iloc[0].location, .5)

    def test_training_and_live_features_agree_for_the_same_cutoff(self):
        history = schedule()
        ranks = pd.DataFrame(columns=["team", "net_rank", "source_through_date"])
        features = build_features(history, ranks)
        first = features.iloc[0]
        day = first["date"]
        game = history[history.date == day].iloc[0]
        live = build_pregame_features(history, game.team, game.opponent, day, game.location, ranks).iloc[0]
        pd.testing.assert_series_equal(first.drop(["team_pts", "date"]).astype(float), live.astype(float), check_names=False)


if __name__ == "__main__":
    unittest.main()
