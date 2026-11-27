import math
import unittest

import numpy as np

from utility.tournament import actual_as_of, parse_tournament, simulate_projection
from itertools import combinations

from utility.bracket_projection import REGIONS, build_projection, meeting_round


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


class ExpandedFieldTests(unittest.TestCase):
    def rankings(self):
        return [{"team": f"Team {i}", "net_rank": i, "selection_rank": i, "conference": f"C{i % 32}",
                 "through_date": "2026-11-11"} for i in range(1, 366)]

    def test_format_follows_the_season(self):
        from utility.bracket_projection import field_format
        self.assertEqual(field_format("2025-26")["size"], 68)
        expanded = field_format("2026-27")
        self.assertEqual((expanded["size"], expanded["auto_slots"], expanded["at_large_slots"]), (76, 32, 44))
        self.assertEqual((expanded["opening_round_games"], expanded["opening_round_teams"]), (12, 24))

    def test_76_team_field_has_32_auto_44_at_large_and_a_24_team_opening_round(self):
        field = build_projection(self.rankings(), {}, size=76)
        self.assertEqual(len(field["field"]), 76)
        self.assertEqual((field["auto_count"], field["at_large_count"]), (32, 44))
        self.assertEqual(sum(t["bid_type"] == "auto" for t in field["field"]), 32)
        self.assertEqual(len(field["first_four"]), 12)
        opening = [t for game in field["first_four"] for t in game["teams"]]
        self.assertEqual(len(opening), 24)
        self.assertEqual(sum(t["bid_type"] == "auto" for t in opening), 12)
        # The opening round is the lowest-ranked automatic and at-large teams.
        autos = sorted((t for t in field["field"] if t["bid_type"] == "auto"), key=lambda t: t["selection_rank"])
        large = sorted((t for t in field["field"] if t["bid_type"] == "at-large"), key=lambda t: t["selection_rank"])
        names = {t["team"] for t in opening}
        self.assertTrue({t["team"] for t in autos[-12:]} <= names)
        self.assertTrue({t["team"] for t in large[-12:]} <= names)
        for game in field["first_four"]:
            self.assertEqual(game["teams"][0]["seed"], game["teams"][1]["seed"])
        # Every region has one team per seed line; 64 slots remain after the opening round.
        for region in field["regions"]:
            seeds = sorted(side["seed"] for game in region["games"] for side in (game["top"], game["bottom"]))
            self.assertEqual(seeds, list(range(1, 17)))
        self.assertEqual(len({t["team"] for t in field["field"]}), 76)

    def test_seeds_follow_selection_rank_on_the_direct_lines(self):
        field = build_projection(self.rankings(), {}, size=76)
        top = [t for t in field["field"] if t["seed"] == 1]
        self.assertEqual(sorted(t["selection_rank"] for t in top), [1, 2, 3, 4])
        self.assertTrue(all(t["selection_rank"] <= 8 for t in field["field"] if t["seed"] <= 2))

    def test_the_seed_list_follows_the_seed_score_when_there_is_one(self):
        # Selection order 1..; the seed-list model prefers team 8 over teams 1-7 (a committee-style resume).
        rankings = self.rankings()
        for row in rankings:
            row["seed_score"] = -row["selection_rank"]
        next(row for row in rankings if row["selection_rank"] == 8)["seed_score"] = 10
        field = build_projection(rankings, {}, size=76)
        first = min(field["field"], key=lambda t: t["seed_list"])
        self.assertEqual(first["selection_rank"], 8)
        self.assertEqual(first["seed"], 1)

    def test_recorded_champion_keeps_its_bid_and_simulation_plays_75_games(self):
        rankings = self.rankings()
        field = build_projection(rankings, {"C12": "Team 300"}, size=76)
        self.assertEqual(next(t for t in field["field"] if t["team"] == "Team 300")["bid_type"], "auto")
        self.assertEqual(sum(t["bid_type"] == "auto" for t in field["field"]), 32)
        rank = {row["team"]: row["net_rank"] for row in rankings}
        result = simulate_projection(field, lambda a, b: (100 - rank[a] / 10, 100 - rank[b] / 10))
        self.assertEqual(len(result["games"]), 75)
        for round_number, expected in [(0, 12), (1, 32), (2, 16), (3, 8), (4, 4), (5, 2), (6, 1)]:
            self.assertEqual(sum(game["round"] == round_number for game in result["games"]), expected)


class BracketingRuleTests(unittest.TestCase):
    def rankings(self, conference=lambda i: f"C{i % 32}"):
        return [{"team": f"Team {i}", "selection_rank": i, "conference": conference(i), "through_date": "2026-11-11"}
                for i in range(1, 366)]

    def regions_of(self, field):
        return {team["team"]: team["region"] for team in field["field"]}

    def test_76_team_opening_round_sits_on_the_11_12_15_and_16_lines(self):
        rankings = [{"team": f"Team {i}", "selection_rank": i, "net_rank": i, "conference": f"P{i % 6}" if i < 120 else f"M{i % 26}",
                     "through_date": "2026-11-11"} for i in range(1, 366)]
        field = build_projection(rankings, {}, size=76)
        games = [(region["name"], side) for region in field["regions"] for g in region["games"] for side in (g["top"], g["bottom"]) if side["play_in"]]
        lines = {}
        for _, side in games:
            lines.setdefault(side["seed"], []).append({team["bid_type"] for team in side["teams"]})
        self.assertEqual({line: len(kinds) for line, kinds in lines.items()}, {11: 2, 12: 4, 15: 2, 16: 4})
        self.assertTrue(all(kinds == {"at-large"} for line in (11, 12) for kinds in lines[line]))
        self.assertTrue(all(kinds == {"auto"} for line in (15, 16) for kinds in lines[line]))
        # The 11- and 15-line winners meet the higher-rated 6 and 2 seeds. That is a placement preference the
        # bracketing rules can override, so check it on a field with no conference conflicts.
        rankings = [{"team": f"Team {i}", "selection_rank": i, "net_rank": i, "conference": f"C{i}", "through_date": "2026-11-11"}
                    for i in range(1, 366)]
        field = build_projection(rankings, {}, size=76)
        games = [(region["name"], side) for region in field["regions"] for g in region["games"] for side in (g["top"], g["bottom"]) if side["play_in"]]
        for line, opposite in ((11, 6), (15, 2)):
            seeds = sorted(((side["teams"][0]["seed_list"], region["name"]) for region in field["regions"] for g in region["games"]
                            for side in (g["top"], g["bottom"]) if side["seed"] == opposite))
            play_in_regions = {name for name, side in games if side["seed"] == line}
            self.assertEqual(play_in_regions, {name for _, name in seeds[:2]})

    def test_opening_round_teams_face_their_neighbor_on_the_seed_list(self):
        field = build_projection(self.rankings(), {}, size=76)
        by_kind = {"auto": [], "at-large": []}
        for game in field["first_four"]:
            a, b = game["teams"]
            self.assertEqual(a["bid_type"], b["bid_type"])
            by_kind[a["bid_type"]].append(sorted((a["seed_list"], b["seed_list"])))
        for kind, pairs in by_kind.items():
            self.assertEqual(len(pairs), 6)
            ranks = sorted(rank for pair in pairs for rank in pair)
            # Pairs are consecutive within their group: 1st with 2nd, 3rd with 4th, and so on.
            expected = [[ranks[i], ranks[i + 1]] for i in range(0, 12, 2)]
            self.assertEqual(sorted(pairs), expected)

    def test_opening_round_avoids_same_conference_and_rematches(self):
        rankings = self.rankings(lambda i: "Twin" if i in (300, 301) else f"C{i % 32}")
        field = build_projection(rankings, {}, size=76)
        for game in field["first_four"]:
            a, b = game["teams"]
            self.assertNotEqual(a["conference"], b["conference"])
        # Rank 350 and 351 would normally be paired; a played game pushes them apart.
        context = {"played": {frozenset(("Team 350", "Team 351"))}}
        field = build_projection(self.rankings(), {}, size=76, context=context)
        for game in field["first_four"]:
            self.assertNotEqual({t["team"] for t in game["teams"]}, {"Team 350", "Team 351"})

    def test_top_line_teams_from_one_conference_land_in_different_regions(self):
        rankings = self.rankings(lambda i: "Big" if i in (1, 2, 3, 4) else f"C{i % 32}")
        field = build_projection(rankings, {}, size=76)
        regions = [team["region"] for team in field["field"] if team["conference"] == "Big" and team["seed"] <= 4]
        self.assertEqual(len(regions), len(set(regions)))

    def test_crowded_top_lines_change_regions_before_anyone_leaves_their_line(self):
        # The 2026-27 forecast's top 16: four SEC and four Big Ten teams, three Big 12, two ACC, two Big East and one
        # more. Every conference rule can be met with all 16 on their true lines (several regions must change at once),
        # so the ACC's second team must not drop a line, as it did when only two-team swaps were tried.
        top = ["B12", "B10", "SEC", "B12", "SEC", "BE", "ACC", "B12", "B10", "SEC", "B10", "WCC", "ACC", "BE", "B10", "SEC"]
        rankings = self.rankings(lambda i: top[i - 1] if i <= 16 else f"C{i % 26}")
        field = build_projection(rankings, {}, size=76)
        top_lines = [team for team in field["field"] if team["selection_rank"] <= 16]
        self.assertTrue(all(team["seed"] == team["true_seed"] for team in top_lines))
        for a, b in combinations(top_lines, 2):
            if a["conference"] == b["conference"]:
                self.assertNotEqual(a["region"], b["region"], (a["team"], b["team"]))

    def test_conference_mates_never_meet_in_the_first_round(self):
        field = build_projection(self.rankings(lambda i: f"P{i % 6}" if i < 120 else f"M{i % 26}"), {}, size=76)
        for region in REGIONS:
            for seed in range(1, 9):
                for top in [t for t in field["field"] if t["region"] == region and t["seed"] == seed]:
                    for bottom in [t for t in field["field"] if t["region"] == region and t["seed"] == 17 - seed]:
                        self.assertNotEqual(top["conference"], bottom["conference"], (top["team"], bottom["team"]))

    def test_conference_mates_cannot_meet_before_the_rules_allow(self):
        # A deep conference: ten teams across the field, each pair scheduled to meet twice.
        rankings = self.rankings(lambda i: "Deep" if i in (5, 9, 13, 17, 21, 25, 29, 33, 37, 45) else f"C{i % 32}")
        meetings = {frozenset((f"Team {a}", f"Team {b}")): 2 for a, b in combinations((5, 9, 13, 17, 21, 25, 29, 33, 37, 45), 2)}
        field = build_projection(rankings, {}, size=76, context={"meetings": meetings})
        deep = [t for t in field["field"] if t["conference"] == "Deep"]
        # Ten teams across four regions cannot all be separated, but none may meet in the first round.
        for a, b in combinations(deep, 2):
            if a["region"] == b["region"] and a["seed"] + b["seed"] != 17:
                self.assertGreaterEqual(meeting_round(a["seed"], b["seed"]), 2)
        self.assertTrue(all(not (a["region"] == b["region"] and a["seed"] + b["seed"] == 17) for a, b in combinations(deep, 2)))

    def test_regions_stay_balanced_and_teams_barely_leave_their_seed_line(self):
        field = build_projection(self.rankings(lambda i: f"C{i % 12}"), {}, size=76)
        self.assertLessEqual(field["placement"]["balance_spread"], 6)
        for team in field["field"]:
            self.assertLessEqual(abs(team["seed"] - team["true_seed"]), 2)
        self.assertLess(sum(abs(m["seed"] - m["true_seed"]) == 2 for m in field["placement"]["moved"]), 4)

    def test_each_region_has_one_slot_per_seed_line_and_all_76_teams(self):
        field = build_projection(self.rankings(lambda i: f"C{i % 12}"), {}, size=76)
        for region in field["regions"]:
            self.assertEqual(sorted(side["seed"] for g in region["games"] for side in (g["top"], g["bottom"])), list(range(1, 17)))
        placed = {t["team"] for r in field["regions"] for g in r["games"] for side in (g["top"], g["bottom"]) for t in side["teams"]}
        self.assertEqual(len(placed), 76)

    def test_bubble_head_to_head_breaks_a_close_call(self):
        rankings = self.rankings()
        # Auto bids go to the best team in each of 32 leagues; Team 40 and 41 sit on the at-large cut line.
        base = build_projection(rankings, {}, size=76)
        names = {t["team"] for t in base["field"]}
        cut = sorted((t for t in base["field"] if t["bid_type"] == "at-large"), key=lambda t: t["selection_rank"])[-1]
        outside = base["first_four_out"][0]
        context = {"results": {frozenset((cut["team"], outside["team"])): {outside["team"]: 1}}}
        swapped = build_projection(rankings, {}, size=76, context=context)
        self.assertIn(outside["team"], {t["team"] for t in swapped["field"]})
        self.assertNotIn(cut["team"], {t["team"] for t in swapped["field"]})
        self.assertIn(cut["team"], names)


class UpsetModelTests(unittest.TestCase):
    def field(self):
        # Six power conferences hold the top 120 teams; 26 small conferences are led by teams ranked 120 and below,
        # so the automatic bids at the bottom of the bracket are realistically weak.
        rankings = [{"team": f"Team {i}", "selection_rank": i, "net_rank": i, "conference": f"P{i % 6}" if i < 120 else f"M{i % 26}",
                     "through_date": "2026-11-11"} for i in range(1, 366)]
        return build_projection(rankings, {}, size=76), {r["team"]: r["selection_rank"] for r in rankings}

    def predictor(self, rank):
        # Adjusted efficiency margin by rank, shaped like real KenPom: about +36 for the best team, 0 at 200th, -15 last.
        def strength(team):
            return float(np.interp(rank[team], (1, 10, 25, 50, 100, 200, 365), (36, 26, 19, 14, 9, 0, -15)))
        return lambda a, b: (70 + (strength(a) - strength(b)) * 0.34, 70 - (strength(a) - strength(b)) * 0.34, 11.0, 30)

    def test_win_probability_uses_the_calibrated_curve_and_blends_kenpom(self):
        from utility.tournament import win_probability
        values = [win_probability(m) for m in (-10, 0, 5, 12)]
        self.assertEqual(values, sorted(values))
        self.assertAlmostEqual(win_probability(0), 0.5)
        self.assertGreater(win_probability(24), 0.95)           # a 24-point favorite is almost certain (a real 1 seed adds its preseason points too)
        self.assertLess(win_probability(24), 0.999)             # but never certain
        # Early in the season KenPom carries the margin; with games played our model counts for more.
        early = win_probability(0, kenpom_margin=20, games=3)
        late = win_probability(0, kenpom_margin=20, games=40)
        self.assertGreater(early, late)
        self.assertGreater(late, 0.5)
        self.assertEqual(win_probability(None, kenpom_margin=10), win_probability(10))

    def test_a_calibrated_bracket_picks_as_many_first_round_upsets_as_the_model_expects(self):
        from utility.tournament import ROUND_POINTS
        field, rank = self.field()
        result = simulate_projection(field, self.predictor(rank), uncertainty={"upset_quota": "calibrated", "deep_upsets": "calibrated", "cinderellas": 1, "seed_sums": None})
        self.assertEqual(len(result["games"]), 75)
        u = result["uncertainty"]
        self.assertEqual(u["method"], "max_expected_points")
        quota = u["upset_quota"]
        self.assertEqual(quota["mode"], "calibrated")
        self.assertEqual(quota["first_round_target"], round(quota["expected_first_round_upsets"]))
        self.assertGreater(quota["first_round_target"], 0)
        first = [g for g in result["games"] if g["round"] == 1]
        self.assertEqual(sum(bool(g.get("upset")) for g in first), quota["first_round_target"])
        # Some of the upsets are double-digit seeds over 1-6 seeds, and one double-digit seed reaches the Sweet 16.
        deep = [g for g in first if g.get("upset") and g["winner"]["seed"] >= 11 and min(t["seed"] for t in g["teams"]) <= 6]
        self.assertEqual(quota["deep_upsets"]["target"], round(quota["deep_upsets"]["expected"]))
        self.assertGreater(quota["deep_upsets"]["target"], 0)
        self.assertGreaterEqual(len(deep), quota["deep_upsets"]["target"])
        sweet_16 = [g["winner"] for g in result["games"] if g["round"] == 2]
        self.assertGreaterEqual(sum(t["seed"] >= 10 for t in sweet_16), 1)
        self.assertEqual(quota["cinderellas"]["picked"], sum(t["seed"] >= 10 for t in sweet_16))
        for game in result["games"]:
            winner = game["teams"][0] if game["teams"][0]["team"] == game["winner"]["team"] else game["teams"][1]
            self.assertEqual(game["win_probability"], winner["win_prob"])     # the cell shows the pick's chance
        expected = sum(ROUND_POINTS[g["round"]] * g["advance_probability"] for g in result["games"])
        self.assertAlmostEqual(u["expected_points"], expected, delta=0.5)
        self.assertEqual(result["champion"]["team"], result["odds"][0]["team"])   # the title pick is the title favorite

    def test_free_bracket_has_the_most_expected_points_and_each_quota_is_exact(self):
        field, rank = self.field()
        best = simulate_projection(field, self.predictor(rank), uncertainty={"upset_quota": None, "deep_upsets": None, "cinderellas": 0, "seed_sums": None})["uncertainty"]["expected_points"]
        for quota in range(0, 13, 3):
            result = simulate_projection(field, self.predictor(rank), uncertainty={"upset_quota": quota, "deep_upsets": None, "cinderellas": 0, "seed_sums": None})
            self.assertEqual(sum(bool(g.get("upset")) for g in result["games"] if g["round"] == 1), quota)
            self.assertLessEqual(result["uncertainty"]["expected_points"], best + 1e-6)

    def test_upset_search_matches_brute_force_on_a_small_bracket(self):
        # Eight teams, three rounds: enumerate all 128 brackets and compare the best for every upset count.
        import itertools
        from utility.tournament import _leaf, _node, _pick_bracket, _solve, _walk
        rng = np.random.default_rng(3)
        strength = dict(zip(range(1, 9), sorted(rng.normal(0, 6, 8), reverse=True)))
        seeds = {f"T{i}": i for i in range(1, 9)}
        p = lambda a, b: 1 / (1 + math.exp(-0.17 * (strength[seeds[a]] - strength[seeds[b]] + 3 * rng.standard_normal() * 0)))
        points = {1: 10, 2: 20, 3: 40}
        order = ["T1", "T8", "T4", "T5", "T3", "T6", "T2", "T7"]
        def tree():
            first = [_node(1, "R", i, _leaf({"team": order[2 * i]}), _leaf({"team": order[2 * i + 1]})) for i in range(4)]
            second = [_node(2, "R", i, first[2 * i], first[2 * i + 1]) for i in range(2)]
            root = _node(3, "R", 0, *second)
            _solve(root, p)
            return root, first, second
        root, first, second = tree()
        brute = {}
        for r1 in itertools.product((0, 1), repeat=4):
            w1 = [order[2 * i + r1[i]] for i in range(4)]
            for r2 in itertools.product((0, 1), repeat=2):
                w2 = [w1[2 * i + r2[i]] for i in range(2)]
                for r3 in (0, 1):
                    champ = w2[r3]
                    value = sum(points[1] * first[i]["dist"][w1[i]] for i in range(4)) + sum(points[2] * second[i]["dist"][w2[i]] for i in range(2)) \
                        + points[3] * root["dist"][champ]
                    k = sum(seeds[w1[i]] > seeds[order[2 * i + 1 - r1[i]]] for i in range(4))
                    brute[k] = max(brute.get(k, -1), value)
        for k, value in brute.items():
            root, _, _ = tree()
            self.assertAlmostEqual(_pick_bracket(root, points, seeds.get, k), value, places=9)
            picks = [n for n in _walk(root) if not n["leaf"] and n["round"] == 1]
            self.assertEqual(sum(seeds[n["pick"]] > min(seeds[c["pick"]] for c in n["children"]) for n in picks), k)
        root, _, _ = tree()
        self.assertAlmostEqual(_pick_bracket(root, points, seeds.get, None), max(brute.values()), places=9)

    def test_cells_show_win_chances_from_the_blended_margin_not_points(self):
        # Our model has A by 4, but early in the season KenPom (B by 10) carries the blend, so B is the likelier winner.
        field, rank = self.field()
        top = field["regions"][0]["games"][0]
        a, b = top["top"]["teams"][0]["team"], top["bottom"]["teams"][0]["team"]
        def predict(x, y):
            if {x, y} == {a, b}:
                m, kenpom = (4.0, -10.0) if x == a else (-4.0, 10.0)
                return 70 + m / 2, 70 - m / 2, None, 2, kenpom
            return self.predictor(rank)(x, y) + (None,)
        result = simulate_projection(field, predict, uncertainty={})
        game = next(g for g in result["games"] if g["round"] == 1 and {t["team"] for t in g["teams"]} == {a, b})
        probability = {t["team"]: t["win_prob"] for t in game["teams"]}
        self.assertGreater(probability[b], 0.5)
        self.assertAlmostEqual(sum(probability.values()), 1.0, places=2)
        self.assertTrue(all("score" not in t for g in result["games"] for t in g["teams"]))   # no point predictions
        self.assertEqual(game["win_probability"], probability[game["winner"]["team"]])

    def test_the_one_bracket_is_the_main_projection(self):
        from utility.tournament import BRACKET_STRATEGIES
        field, rank = self.field()
        result = simulate_projection(field, self.predictor(rank), uncertainty={})
        strategies = result["strategies"]
        self.assertEqual(result["strategy_order"], ["best"])
        self.assertEqual(list(BRACKET_STRATEGIES), ["best"])
        self.assertEqual(result["uncertainty"]["strategy"], "best")
        self.assertEqual(result["games"], strategies["best"]["games"])
        self.assertEqual(strategies["best"]["expected_points"], result["uncertainty"]["expected_points"])
        self.assertEqual(len(strategies["best"]["games"]), 75)
        self.assertEqual(strategies["best"]["champion"], strategies["best"]["games"][-1]["winner"])

    def test_round_by_round_hits_each_band_with_the_likeliest_results(self):
        # The older seed-sum method, still available as a setting.
        from utility.tournament import load_calibration
        field, rank = self.field()
        result = simulate_projection(field, self.predictor(rank), uncertainty={"seed_sums": "typical"})
        sums = load_calibration()["madness"]["round_seed_sums"]
        rows = result["uncertainty"]["upset_quota"]["seed_sums"]["rounds"]
        for row in rows:
            low, high = row["target"]
            levels = sums[str(row["round"])]
            self.assertTrue(levels["p25"] <= low <= high <= levels["p75"], row)
        for number in (3, 4):                                                   # no seed lower than history allows
            limit = sums[str(number)]["lowest_seed"]
            self.assertTrue(all(g["winner"]["seed"] <= limit for g in result["games"] if g["round"] == number), number)
        for row in rows[:4]:                                                    # the early rounds always have room to land
            low, high = row["target"]
            self.assertTrue(low <= row["picked"] <= high, row)

    def test_the_bracket_is_built_around_the_historical_seed_counts(self):
        # Each round's picks sit near how many of each seed real tournaments advance (the pillars), much nearer than
        # the likeliest picks alone; no seed goes further than history has seen; the matchups decide who survives.
        from collections import Counter
        from utility.tournament import load_calibration
        madness = load_calibration()["madness"]
        pillars, lowest = madness["round_seed_counts"], madness["round_seed_sums"]
        field, rank = self.field()
        predictor = self.predictor(rank)
        built = simulate_projection(field, predictor, uncertainty={})["games"]
        plain = simulate_projection(field, predictor, uncertainty={"seed_counts": 0.000001})["games"]

        def miss(games):
            total = 0.0
            for number in range(1, 7):
                picked = Counter(g["winner"]["seed"] for g in games if g["round"] == number)
                total += sum(abs(picked[seed] - pillars[str(number)].get(str(seed), 0.0)) for seed in range(1, 17))
            return total
        self.assertLess(miss(built), 0.6 * miss(plain))
        first = [g for g in built if g["round"] == 1]
        self.assertTrue(7 <= sum(bool(g["upset"]) for g in first) <= 11)        # a typical March: about 9
        for number in range(1, 7):
            limit = lowest[str(number)]["lowest_seed"]
            self.assertTrue(all(g["winner"]["seed"] <= limit for g in built if g["round"] == number), number)
        # Who survives follows the matchups: no long shots (a 13-over-4 at about 20% is what history's 13 seeds win).
        self.assertTrue(all(g["win_probability"] >= 0.15 for g in first if g["upset"]))

    def test_madness_targets_find_the_best_bracket_with_those_counts(self):
        # Eight teams on real seed lines: 12s and 13s can make deep upsets and Sweet 16 runs (round 2 here).
        import itertools
        from utility.tournament import _leaf, _node, _pick_with_targets, _solve, _walk, bracket_counts
        seeds = {"A1": 1, "A16": 16, "A8": 8, "A9": 9, "A5": 5, "A12": 12, "A4": 4, "A13": 13}
        strength = {"A1": 30, "A16": 2, "A8": 17, "A9": 16, "A5": 20, "A12": 15, "A4": 21, "A13": 12}
        p = lambda a, b: 1 / (1 + math.exp(-0.13 * (strength[a] - strength[b])))
        order = list(seeds)
        points = {1: 10, 2: 20, 3: 40}
        def tree():
            first = [_node(1, "R", i, _leaf({"team": order[2 * i]}), _leaf({"team": order[2 * i + 1]})) for i in range(4)]
            second = [_node(2, "R", i, first[2 * i], first[2 * i + 1]) for i in range(2)]
            root = _node(3, "R", 0, *second)
            _solve(root, p)
            return root, [n for n in _walk(root) if not n["leaf"]]
        root, nodes = tree()
        by_round = {r: [n for n in nodes if n["round"] == r] for r in (1, 2, 3)}
        brackets = []
        for r1 in itertools.product((0, 1), repeat=4):
            w1 = [order[2 * i + r1[i]] for i in range(4)]
            for r2 in itertools.product((0, 1), repeat=2):
                w2 = [w1[2 * i + r2[i]] for i in range(2)]
                for champ in w2:
                    ev = sum(points[1] * by_round[1][i]["dist"][w1[i]] for i in range(4)) \
                        + sum(points[2] * by_round[2][i]["dist"][w2[i]] for i in range(2)) + points[3] * by_round[3][0]["dist"][champ]
                    losers = [order[2 * i + 1 - r1[i]] for i in range(4)]
                    upsets = sum(seeds[w] > seeds[l] for w, l in zip(w1, losers))
                    deep = sum(seeds[w] >= 11 and seeds[l] <= 6 for w, l in zip(w1, losers))
                    brackets.append((ev, upsets, deep, sum(seeds[w] >= 10 for w in w2)))
        for quota, deep_target, cinderella_target in ((1, 1, 0), (1, 0, 1), (2, 1, 1), (2, 2, 1), (3, 2, 2)):
            feasible = [ev for ev, k, d, c in brackets if k == quota and d >= deep_target and c >= cinderella_target]
            root, nodes = tree()
            counts = _pick_with_targets(root, nodes, points, seeds.get, quota, deep_target, cinderella_target)
            self.assertEqual(counts, bracket_counts(nodes, seeds.get))
            self.assertEqual(counts[0], quota)
            self.assertGreaterEqual(counts[1], deep_target)
            self.assertGreaterEqual(counts[2], cinderella_target)
            ev = sum(points[n["round"]] * n["dist"][n["pick"]] for n in nodes)
            self.assertAlmostEqual(ev, max(feasible), places=6, msg=(quota, deep_target, cinderella_target))

    def _seven_ten_field(self, p_dog):
        # 7 v 10: a first-round game with no Opening Round game feeding it (the 76-team field puts those on 11, 12, 15, 16).
        field, rank = self.field()
        seeds = {t["team"]: t["seed"] for r in field["regions"] for g in r["games"] for s in ("top", "bottom") for t in g[s]["teams"]}
        from utility.tournament import load_calibration
        slope = load_calibration()["logistic_slope"]
        def predict(a, b):
            better, worse = (a, b) if seeds[a] < seeds[b] else (b, a)
            if (seeds[better], seeds[worse]) == (7, 10):
                margin = -math.log(p_dog / (1 - p_dog)) / slope
            else:
                margin = 30.0 if seeds[better] < seeds[worse] else 0.0
            m = margin if a == better else -margin
            return 70 + m / 2, 70 - m / 2, None, 40, m
        return field, predict

    def test_likelier_underdog_is_picked_and_close_underdogs_are_watched(self):
        for p_dog, picked in ((0.58, True), (0.42, False)):
            field, predict = self._seven_ten_field(p_dog)
            result = simulate_projection(field, predict, uncertainty={"upset_quota": None, "deep_upsets": None, "cinderellas": 0, "seed_sums": None})
            games = [g for g in result["games"] if g["round"] == 1 and sorted(t["seed"] for t in g["teams"]) == [7, 10]]
            self.assertEqual(len(games), 4)
            self.assertTrue(all(bool(g["upset"]) == picked for g in games), p_dog)
            watched = [w for w in result["uncertainty"]["upset_watch"] if (w["favorite_seed"], w["underdog_seed"]) == (7, 10)]
            self.assertEqual(len(watched), 0 if picked else 4)
            self.assertTrue(all(abs(w["underdog_win_prob"] - p_dog) < 0.01 for w in watched))

    def test_quota_takes_the_closest_underdogs_and_watches_the_rest(self):
        # Four 10 seeds at 42% and everything else lopsided: the model expects about 1.7 upsets, so two 10s are picked.
        field, predict = self._seven_ten_field(0.42)
        result = simulate_projection(field, predict, uncertainty={"upset_quota": "calibrated", "deep_upsets": "calibrated", "cinderellas": 1, "seed_sums": None})
        quota = result["uncertainty"]["upset_quota"]
        from utility.tournament import load_calibration
        lopsided = 1 / (1 + math.exp(30.0 * load_calibration()["logistic_slope"]))       # the other 28 games, 30-point favorites
        self.assertAlmostEqual(quota["expected_first_round_upsets"], 4 * 0.42 + 28 * lopsided, delta=0.02)
        self.assertEqual(quota["first_round_target"], 2)
        upsets = [g for g in result["games"] if g["round"] == 1 and g.get("upset")]
        self.assertEqual(len(upsets), 2)
        self.assertTrue(all(g["winner"]["seed"] == 10 and abs(g["win_probability"] - 0.42) < 0.01 for g in upsets))
        watched = [w for w in result["uncertainty"]["upset_watch"] if (w["favorite_seed"], w["underdog_seed"]) == (7, 10)]
        self.assertEqual(len(watched), 2)

    def test_the_pick_is_the_team_likelier_to_win_the_slot_path_included(self):
        # The 5 beats the 4 head-to-head (55%) but must first survive a 45% upset bid; the 4 has an easy first game.
        # Expected points follow who is likelier to win the second-round slot, so the 4 advances.
        field, rank = self.field()
        seeds = {t["team"]: t["seed"] for r in field["regions"] for g in r["games"] for s in ("top", "bottom") for t in g[s]["teams"]}
        from utility.tournament import load_calibration
        slope = load_calibration()["logistic_slope"]
        dog_odds = {(5, 12): 0.45, (4, 5): 0.55, (4, 12): 0.40, (4, 13): 0.02}
        def predict(a, b):
            better, worse = (a, b) if seeds[a] <= seeds[b] else (b, a)
            p_dog = dog_odds.get((seeds[better], seeds[worse]))
            margin = -math.log(p_dog / (1 - p_dog)) / slope if p_dog else (30.0 if seeds[better] < seeds[worse] else 0.0)
            m = margin if a == better else -margin
            return 70 + m / 2, 70 - m / 2, None, 40, m
        result = simulate_projection(field, predict, uncertainty={"upset_quota": None, "deep_upsets": None, "cinderellas": 0, "seed_sums": None})
        second = [g for g in result["games"] if g["round"] == 2 and sorted(t["seed"] for t in g["teams"]) == [4, 5]]
        self.assertEqual(len(second), 4)
        for game in second:
            self.assertEqual(game["winner"]["seed"], 4)
            self.assertAlmostEqual(game["win_probability"], 0.45, places=2)               # the underdog in the matchup itself
            self.assertAlmostEqual(game["advance_probability"], 0.98 * (0.55 * 0.45 + 0.45 * 0.60), places=2)

    def test_preseason_term_moves_close_games_only(self):
        from utility.tournament import preseason_margin
        field, rank = self.field()
        top = field["regions"][0]["games"][3]                          # the 4-13 game
        four, thirteen = top["top"]["teams"][0]["team"], top["bottom"]["teams"][0]["team"]
        base = self.predictor(rank)
        def predict(x, y):
            if {x, y} == {four, thirteen}:
                m = 1.0 if x == four else -1.0                         # the 4 by a point
                return 70 + m / 2, 70 - m / 2, None, 40
            return base(x, y)
        votes = {thirteen: 400.0}                                      # a preseason top-10 team that slid to a 13 seed
        boost = lambda a, b: preseason_margin(votes.get(a, 0), votes.get(b, 0), 0.1)   # 2 points to the 13
        plain = simulate_projection(field, predict, uncertainty={"upset_quota": None, "deep_upsets": None, "cinderellas": 0, "seed_sums": None})
        boosted = simulate_projection(field, predict, uncertainty={"upset_quota": None, "deep_upsets": None, "cinderellas": 0, "seed_sums": None, "preseason_margin": boost})
        game = lambda result: next(g for g in result["games"] if g["round"] == 1 and {t["team"] for t in g["teams"]} == {four, thirteen})
        self.assertEqual(game(plain)["winner"]["team"], four)
        self.assertEqual(game(boosted)["winner"]["team"], thirteen)
        self.assertAlmostEqual(game(boosted)["preseason_points"], 2.0)
        # Lopsided games do not flip.
        self.assertEqual([g["winner"]["team"] for g in plain["games"] if g["round"] == 1 and g is not game(plain)],
                         [g["winner"]["team"] for g in boosted["games"] if g["round"] == 1 and {t["team"] for t in g["teams"]} != {four, thirteen}])

    def test_preseason_margin_uses_square_root_votes(self):
        from utility.tournament import preseason_margin
        self.assertAlmostEqual(preseason_margin(1600, 0, 0.12), 4.8)
        self.assertAlmostEqual(preseason_margin(400, 100, 0.12), 1.2)
        self.assertEqual(preseason_margin(400, 0, None), 0.0)
        self.assertEqual(preseason_margin(None, None, 0.12), 0.0)

    def test_deterministic_mode_advances_the_better_score(self):
        field, rank = self.field()
        result = simulate_projection(field, self.predictor(rank))
        for game in result["games"]:
            a, b = game["teams"]
            self.assertEqual(game["winner"]["team"], a["team"] if a["score"] >= b["score"] else b["team"])
        self.assertNotIn("uncertainty", result)

    def test_title_odds_are_exact_probabilities(self):
        field, rank = self.field()
        result = simulate_projection(field, self.predictor(rank), uncertainty={})
        odds = result["odds"]
        self.assertAlmostEqual(sum(row["champion"] for row in odds), 1.0, delta=76 * 0.00005)   # each rounded to 4 places
        self.assertAlmostEqual(sum(row["final_four"] for row in odds), 4.0, places=2)
        self.assertAlmostEqual(sum(row["second_round"] for row in odds), 32.0, places=2)
        self.assertEqual(len(odds), 76)
        for row in odds:
            self.assertGreaterEqual(row["second_round"], row["sweet_16"])
            self.assertGreaterEqual(row["sweet_16"], row["elite_8"])
            self.assertGreaterEqual(row["elite_8"], row["final_four"])
            self.assertGreaterEqual(row["final_four"], row["title_game"])
            self.assertGreaterEqual(row["title_game"], row["champion"])
        opening = [row for row in odds if row["opening_round"] is not None]
        self.assertEqual(len(opening), 24)
        for row in opening:
            self.assertGreaterEqual(row["opening_round"], row["second_round"])
        favorites = [row for row in odds if row["seed"] == 1]
        underdogs = [row for row in odds if row["seed"] == 16 and row["opening_round"] is None]
        self.assertTrue(all(row["second_round"] > 0.85 for row in favorites))
        self.assertTrue(all(row["second_round"] < 0.15 for row in underdogs))


class CalibrationFileTests(unittest.TestCase):
    def setUp(self):
        from utility.tournament import load_calibration
        self.calibration = load_calibration()

    def test_calibration_summarizes_seventeen_tournaments(self):
        c = self.calibration
        self.assertEqual(c["years"][0], 2008)
        self.assertGreaterEqual(c["games"], 1000)
        self.assertTrue(0.12 < c["logistic_slope"] < 0.22)             # about a 8-14 point single-game spread

    def test_backtest_realistic_brackets_and_what_they_cost(self):
        bt, history = self.calibration["backtest"], self.calibration["madness"]
        self.assertEqual(bt["tournaments"], 16)
        best, ratings, top = bt["best"], bt["ratings_max_ev"], bt["max_expected_points"]
        self.assertGreater(top["points"], ratings["points"] + 25)                                    # the preseason term pays
        # Real-looking brackets cost points against the pure maximum-expected-points bracket.
        self.assertGreaterEqual(top["points"], best["points"])
        # Best looks like a typical March, round by round.
        self.assertLess(abs(best["first_round_upsets_picked"] - bt["actual_first_round_upsets"]), 1.0)
        self.assertLess(abs(best["cinderellas_picked"] - history["double_digit_sweet_16"]), 0.75)
        self.assertLess(abs(best["elite_eight_cinderellas_picked"] - history["double_digit_elite_8"]), 0.5)
        self.assertGreater(best["first_round_upset_precision"], 0.45)

    def test_round_seed_sums_are_in_the_calibration(self):
        sums = self.calibration["madness"]["round_seed_sums"]
        self.assertEqual(sorted(sums), ["1", "2", "3", "4", "5", "6"])
        medians = [sums[r]["median"] for r in "123456"]
        self.assertEqual(medians, sorted(medians, reverse=True))                # fewer teams, smaller sums
        self.assertTrue(10 <= sums["4"]["median"] <= 16)                         # a Final Four is rarely all top seeds
        self.assertEqual(sums["6"]["median"], 1)

    def test_real_tournaments_almost_always_have_a_double_digit_sweet_16_team(self):
        m = self.calibration["madness"]
        self.assertGreaterEqual(m["tournaments_with_double_digit_sweet_16"], m["tournaments"] - 2)
        self.assertTrue(1.5 < m["double_digit_sweet_16"] < 3.0)
        self.assertTrue(4.0 < m["deep_first_round_upsets"] < 7.0)
        self.assertTrue(0.3 < m["double_digit_elite_8"] < 1.2)

    def test_preseason_weight_is_modest_and_out_of_sample_better(self):
        pre = self.calibration["preseason"]
        self.assertTrue(0.05 < pre["points_per_sqrt_vote"] < 0.25)       # a unanimous No. 1 is worth two to ten points
        self.assertLess(pre["log_loss"]["with_preseason"], pre["log_loss"]["ratings_only"])
        ablation = self.calibration["ablation"]
        shipped = next(row for row in ablation.values() if row["shipped"])
        for name in ("ratings average", "ratings + seed gap", "KenPom margin", "seed gap only"):
            self.assertLess(shipped["log_loss"], ablation[name]["log_loss"], name)

    def test_first_round_pairings_match_what_history_shows(self):
        pairs = self.calibration["pairings"]
        self.assertEqual(sorted(pairs), sorted(f"{s}-{17 - s}" for s in range(1, 9)))
        rates = [pairs[f"{s}-{17 - s}"]["rate"] for s in range(1, 9)]
        self.assertEqual(rates, sorted(rates))                          # 1-16 is the rarest upset, 8-9 the likeliest
        self.assertLess(rates[0], 0.06)
        self.assertGreater(rates[-1], 0.4)
        for pairing in pairs.values():
            self.assertEqual(pairing["games"], 68 if pairing["games"] != 67 else 67)


class HistoryModuleTests(unittest.TestCase):
    def test_isotonic_pooling_removes_noise_and_keeps_the_average(self):
        from modeling.tournament_history import isotonic_decreasing
        raw, weight = [.485, .403, .485, .412, .221, .118], [68] * 6
        fitted = isotonic_decreasing(raw, weight)
        self.assertEqual(fitted, sorted(fitted, reverse=True))
        self.assertAlmostEqual(sum(fitted) / 6, sum(raw) / 6)
        self.assertEqual(fitted[0], raw[0])                              # the first block is already in order

    def test_games_load_and_rebuild_into_real_brackets_when_the_dataset_is_cached(self):
        from pathlib import Path
        root = Path.home() / ".cache/kagglehub/datasets/nishaanamin/march-madness-data/versions"
        versions = sorted(root.glob("*/Tournament Matchups.csv")) if root.exists() else []
        if not versions:
            self.skipTest("march-madness-data is not downloaded (python -m modeling.tournament_history downloads it)")
        from modeling.tournament_history import load_games, prepare_years
        games = load_games(versions[-1].parent)
        self.assertEqual(games.year.nunique(), 17)
        first = games[games["round"] == 64]
        self.assertEqual(int(first[(first.a_seed == 1) & (first.b_seed == 16)].upset.sum()), 2)   # UMBC and FDU
        votes = np.r_[games.a_ap, games.b_ap]
        self.assertTrue((votes > 0).any() and votes.max() <= 1825)      # preseason AP votes, top 25 only (up to 73 voters x 25)
        prepared = prepare_years(games)
        self.assertEqual(len(prepared), 16)
        for entry in prepared:
            for region in entry["projection"]["regions"]:
                seeds = sorted(side["seed"] for g in region["games"] for side in (g["top"], g["bottom"]))
                self.assertEqual(seeds, list(range(1, 17)))


if __name__ == "__main__":
    unittest.main()
