import unittest

from utility.season_transition import build_transition, class_experience


def roster(player, player_id, team="Home", class_year="JR"):
    return {"player": player, "player_id": player_id, "team": team, "class_year": class_year}


def stats(player, team="Home", gp=10, mp=100, pts=50, **other):
    return {"player": player, "team": team, "gp": gp, "mp": mp, "pts": pts,
            "trb": 20, "ast": 10, "stl": 3, "blk": 2, "fg3m": 5,
            "fgm": 20, "fga": 40, "fg3a": 10, "ftm": 5, "fta": 10, "tov": 5, **other}


class TransitionTests(unittest.TestCase):
    def build(self, current, old, boxes, aliases=()):
        return build_transition("Home", "2026-27", current, old, boxes, aliases)

    def test_returning_percentages_use_totals_not_per_game_averages(self):
        old = [roster("Return", "return-1", class_year="SO"), roster("Leave", "leave-1", class_year="SR")]
        result = self.build([roster("Return", "return-1")], old,
                            [stats("Return", gp=1, mp=40, pts=20), stats("Leave", gp=20, mp=160, pts=80)])
        self.assertEqual(result["counts"]["departed"], 1)
        retention = {row["stat"]: row["percent"] for row in result["retention"]}
        self.assertEqual(retention["mp"], 20)
        self.assertEqual(retention["pts"], 20)
        self.assertEqual(result["experience"]["change"], 0)

    def test_transfer_has_prior_team_and_per_game_stats(self):
        result = self.build([roster("Transfer", "transfer-1")],
                            [roster("Transfer", "transfer-1", "Away")], [stats("Transfer", "Away")])
        transfer = result["transfers"][0]
        self.assertEqual(transfer["previous_teams"], ["Away"])
        self.assertEqual(transfer["previous_stats"]["per_game"]["pts"], 5)
        self.assertEqual(transfer["previous_stats"]["efg_pct"], 0.5625)

    def test_roster_only_transfer_and_box_score_only_transfer(self):
        result = self.build([roster("Bench", "bench-1"), roster("Scorer", "scorer-1")],
                            [roster("Bench", "bench-1", "Away")], [stats("Scorer", "Other")])
        self.assertEqual(len(result["transfers"]), 2)
        self.assertIsNone(result["transfers"][0]["previous_stats"])

    def test_ids_override_colliding_names_and_support_name_changes(self):
        old = [roster("Same Name", "someone-2"), roster("Old Name", "rename-1")]
        result = self.build([roster("Same Name", "someone-1"), roster("New Name", "rename-1")], old,
                            [stats("Same Name"), stats("Old Name")])
        self.assertEqual([row["player_id"] for row in result["returning"]], ["rename-1"])
        self.assertEqual(result["returning"][0]["previous_stats"]["per_game"]["pts"], 5)
        self.assertEqual(len(result["unclassified"]), 1)

    def test_ambiguous_name_is_not_classified_as_a_transfer(self):
        result = self.build([roster("Common Name", "common-1")], [],
                            [stats("Common Name", "Away"), stats("Common Name", "Other")])
        self.assertEqual(len(result["transfers"]), 0)
        self.assertEqual(len(result["unclassified"]), 1)

    def test_box_score_suffix_change_does_not_duplicate_prior_roster(self):
        result = self.build([roster("CJ Ingram II", "cj-ingram-ii-1")],
                            [roster("CJ Ingram", "cj-ingram-ii-1")], [stats("CJ Ingram II")])
        self.assertEqual(result["counts"]["previous"], 1)
        self.assertEqual(result["counts"]["returning"], 1)
        self.assertEqual(result["returning"][0]["previous_stats"]["per_game"]["pts"], 5)

    def test_missing_current_roster_is_not_total_turnover(self):
        result = self.build([], [roster("Prior", "prior-1")], [stats("Prior")])
        self.assertIsNone(result["counts"]["departed"])
        self.assertEqual(result["departures"], [])
        self.assertTrue(all(row["percent"] is None for row in result["retention"]))

    def test_aliases_and_dash_variants_do_not_create_transfers(self):
        result = build_transition("St. Peter's", "2026-27",
            [roster("Return", "return-1", "St. Peter's")],
            [roster("Return", "return-1", "St. Peter's")],
            [stats("Return", "Saint Peter's")], [("Saint Peter's", "St. Peter's")])
        self.assertEqual(len(result["returning"]), 1)
        self.assertEqual(result["returning"][0]["previous_stats"]["per_game"]["pts"], 5)

    def test_freshmen_unknown_classes_and_zero_denominators(self):
        result = self.build([roster("Fresh", "fresh-1", class_year="FR"), roster("Unknown", "unknown-1", class_year=None)], [], [])
        self.assertEqual(len(result["freshmen"]), 1)
        self.assertEqual(result["experience"]["current"]["known"], 1)
        self.assertIsNone(result["experience"]["change"])
        self.assertEqual(class_experience("R-SR"), 3)
        self.assertEqual(class_experience("GR"), 4)


if __name__ == "__main__":
    unittest.main()
