import unittest

from utility.bracket_rankings import build_composite_rankings
from utility.bracket_projection import build_projection


class BracketRankingsTests(unittest.TestCase):
    def test_composite_blend_works_without_net(self):
        teams = [dict(team=f"Team {i}", conference=f"C{i % 4}") for i in range(1, 81)]
        kenpom = [dict(team=f"Team {i}", kenpom_rank=81 - i, net_rating=20 - i / 10) for i in range(1, 81)]
        ap = [dict(team=f"Team {i}", rank=i) for i in range(1, 11)]
        standings = [dict(team=f"Team {i}", wins=10 - i % 3, losses=i % 3) for i in range(1, 81)]
        sos = [dict(team=f"Team {i}", sos=0.55 + i / 1000) for i in range(1, 81)]

        rankings = build_composite_rankings(teams, kenpom, ap, standings, sos, "2026-11-11")
        self.assertEqual(len(rankings), 80)
        self.assertEqual(rankings[0]["selection_rank"], 1)
        self.assertEqual(rankings[0]["ranking_source"], "composite")
        self.assertEqual(rankings[0]["through_date"], "2026-11-11")

        projection = build_projection(rankings, {})
        self.assertEqual(len(projection["field"]), 68)
        self.assertIn("KenPom", projection["method"])
        self.assertTrue(all("selection_rank" in row for row in projection["field"]))

    def test_kenpom_and_ap_lead_while_record_and_schedule_only_break_ties(self):
        names = ["Duke", "Houston", "Arizona State", "Soft Schedule", "Unranked Mid"]
        teams = [dict(team=name, conference=f"C{i}") for i, name in enumerate(names)]
        kenpom = [dict(team="Duke", kenpom_rank=2), dict(team="Houston", kenpom_rank=4),
                  dict(team="Arizona State", kenpom_rank=58), dict(team="Soft Schedule", kenpom_rank=120),
                  dict(team="Unranked Mid", kenpom_rank=30)]
        ap = [dict(team="Duke", rank=2), dict(team="Houston", rank=8)]
        # A perfect record against a weak schedule must not outrank KenPom and AP.
        standings = [dict(team="Soft Schedule", wins=3, losses=0), dict(team="Duke", wins=2, losses=1),
                     dict(team="Houston", wins=2, losses=1), dict(team="Arizona State", wins=3, losses=0)]
        sos = [dict(team="Soft Schedule", sos=0.2), dict(team="Duke", sos=0.7)]
        order = [row["team"] for row in build_composite_rankings(teams, kenpom, ap, standings, sos, "2026-11-11")]
        self.assertEqual(order[:2], ["Duke", "Houston"])
        self.assertLess(order.index("Unranked Mid"), order.index("Arizona State"))
        self.assertLess(order.index("Arizona State"), order.index("Soft Schedule"))

    def test_net_is_only_labeled_when_published_and_resume_adjusts_order(self):
        teams = [dict(team=f"T{i}", conference="C") for i in range(1, 6)]
        kenpom = [dict(team=f"T{i}", kenpom_rank=i) for i in range(1, 6)]
        plain = build_composite_rankings(teams, kenpom, (), (), (), "2026-11-11")
        self.assertTrue(all(row["net_rank"] is None for row in plain))
        net = [dict(team=f"T{i}", net_rank=i, quad1_wins=6 if i == 3 else 0) for i in range(1, 6)]
        refined = build_composite_rankings(teams, kenpom, (), (), (), "2026-11-11", net=net)
        self.assertEqual(refined[0]["team"], "T3")
        self.assertEqual(next(r for r in refined if r["team"] == "T3")["net_rank"], 3)
        self.assertIn("NET", refined[0]["ranking_basis"])


if __name__ == "__main__":
    unittest.main()
