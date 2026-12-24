from collections import Counter
from unittest import TestCase

from utility.bracket_projection import build_projection
from utility.tournament import simulate_projection
from utility.tournament_sites import assign, attach_games, SITES, PODS, REGIONAL


class SiteTests(TestCase):
    def setUp(self):
        names = {1: "Creighton", 2: "BYU", 3: "St. John's (NY)", 4: "Louisville", 13: "Minnesota"}
        ranking = [dict(team=names.get(i, f"School {i}"), conference=f"C{i%32}", net_rank=i,
                        selection_rank=i, through_date="2026-12-12") for i in range(1, 366)]
        self.field = build_projection(ranking, {}, size=76)

    def test_host_exclusions_travel_and_bracket_continuity(self):
        plan = assign(self.field, {"Creighton": SITES["Kansas City"][3]}, {"Pittsburgh": {"Creighton"}})
        self.assertIsNotNone(plan)
        self.assertEqual(self.field["field"][0]["region"], "Midwest")
        self.assertEqual([r["games"][0]["top"]["teams"][0]["seed_list"] for r in self.field["regions"]],
                         [1, 4, 2, 3])
        for t in self.field["field"]:
            self.assertNotIn(t["team"], SITES[REGIONAL[t["region"]]][2])
            if t["team"] == "BYU":
                self.assertIn(t["region"], {"South", "West"})
        result = simulate_projection(self.field, lambda a, b: (80, 75))
        attach_games(result, plan)
        counts = Counter()
        feeds = {}
        for g in result["games"]:
            r, site = g["round"], g["site"]
            city = site["city"]
            counts[city, site["date"]] += 1
            for t in g["teams"]:
                self.assertNotIn(t["team"], SITES[city][2])
                if t["team"] == "Creighton":
                    self.assertNotEqual(city, "Pittsburgh")
                if r == 0:
                    feeds[t["team"]] = int(site["date"][-2:])
                if r == 1 and t["team"] in feeds:
                    self.assertEqual(int(site["date"][-2:]), feeds[t["team"]] + 2)
        for city in ("Wichita", "Dayton"):
            for day in ("16", "17"):
                self.assertEqual(counts[city, "2027-03-"+day], 3)
        for city in PODS:
            self.assertEqual(sorted(n for (c, _), n in counts.items() if c == city), [2, 4])
        self.assertEqual(counts["Detroit", "2027-04-05"], 1)

    def test_impossible_restrictions_do_not_publish_a_bad_assignment(self):
        self.assertIsNone(assign(self.field, {}, {c: {"Creighton"} for c in PODS}))
