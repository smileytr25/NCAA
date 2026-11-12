import math
import unittest

import numpy as np

from utility.tournament import actual_as_of, parse_tournament, simulate_projection
from itertools import combinations

from utility.bracket_projection import build_projection, meeting_round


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
        self.assertGreater(win_probability(24), 0.97)           # a 24-point favorite is almost certain
        self.assertLess(win_probability(24), 0.999)             # but never certain
        # Early in the season KenPom carries the margin; with games played our model counts for more.
        early = win_probability(0, kenpom_margin=20, games=3)
        late = win_probability(0, kenpom_margin=20, games=40)
        self.assertGreater(early, late)
        self.assertGreater(late, 0.5)
        self.assertEqual(win_probability(None, kenpom_margin=10), win_probability(10))

    def test_upset_is_picked_exactly_when_the_underdog_clears_its_pairing_threshold(self):
        from utility.tournament import load_calibration, upset_threshold
        calibration = load_calibration()
        field, _ = self.field()
        seeds = {t["team"]: t["seed"] for r in field["regions"] for g in r["games"] for s in ("top", "bottom") for t in g[s]["teams"]}
        threshold = upset_threshold(calibration, 1, 7)                     # 5-12
        slope = calibration["logistic_slope"]
        def margin_for(p_dog):                                              # margin for the 5 seed so the 12 wins with p_dog
            return -math.log(p_dog / (1 - p_dog)) / slope
        for p_dog, expected in ((threshold + 0.04, True), (threshold - 0.04, False)):
            def predict(a, b, p_dog=p_dog):
                better, worse = (a, b) if seeds[a] < seeds[b] else (b, a)
                gap = abs(seeds[a] - seeds[b])
                margin = margin_for(p_dog) if (seeds[better], seeds[worse]) == (5, 12) else 30.0
                m = margin if a == better else -margin
                return 70 + m / 2, 70 - m / 2, None, 40, m
            unguarded = {**calibration, "upset_range_per_round": {}, "pair_count_limits": {}, "pair_rates": {}, "double_digit_limits": {}}   # isolate the threshold rule
            result = simulate_projection(field, predict, uncertainty={"trials": 1, "calibration": unguarded})
            games = [g for g in result["games"] if g["round"] == 1 and sorted(t["seed"] for t in g["teams"]) == [5, 12]]
            self.assertEqual(len(games), 4)
            self.assertTrue(all(bool(g["upset"]) == expected for g in games), (p_dog, threshold))

    def test_range_guard_keeps_each_round_within_what_real_tournaments_have_shown(self):
        from utility.tournament import load_calibration
        calibration = load_calibration()
        field, rank = self.field()
        flat = lambda value: {"thresholds": {k: {g: value for g in v} for k, v in calibration["thresholds"].items()},
                              "pair_thresholds": {k: {pair: value for pair in v} for k, v in calibration["pair_thresholds"].items()}}
        loose = {**calibration, **flat(0.01)}
        many = simulate_projection(field, self.predictor(rank), uncertainty={"trials": 1, "calibration": loose})
        strict = {**calibration, **flat(0.5)}
        few = simulate_projection(field, self.predictor(rank), uncertainty={"trials": 1, "calibration": strict})
        first_many = next(r for r in many["uncertainty"]["rounds"] if r["round"] == 1)["upsets_picked"]
        first_few = next(r for r in few["uncertainty"]["rounds"] if r["round"] == 1)["upsets_picked"]
        low, high = calibration["upset_range_per_round"]["64"]
        # Loose thresholds would upset nearly every game; the guard holds the round to the most ever seen. Only the
        # underdog calls the model itself makes (a lower seed it rates higher) escape the cap.
        natural = sum(1 for g in many["games"] if g["round"] == 1 and g.get("upset") and
                      max(g["teams"], key=lambda t: t["seed"])["win_prob"] > 0.5)
        self.assertLessEqual(first_many, high + natural)
        self.assertGreater(first_many, first_few)           # and the loose bracket still has more upsets than the strict one
        self.assertEqual(first_few, 0)  # No historical minimum manufactures upset picks.

    def test_double_digit_seeds_do_not_crowd_the_elite_eight(self):
        from utility.tournament import load_calibration
        calibration = load_calibration()
        field, rank = self.field()
        loose = {**calibration, "thresholds": {k: {g: 0.01 for g in v} for k, v in calibration["thresholds"].items()},
                 "pair_thresholds": {k: {pair: 0.01 for pair in v} for k, v in calibration["pair_thresholds"].items()}}
        result = simulate_projection(field, self.predictor(rank), uncertainty={"trials": 1, "calibration": loose})
        limits = calibration["double_digit_limits"]
        reaching = lambda rnd: [g for g in result["games"] if g["round"] == rnd and g["winner"]["seed"] >= 10]
        natural = lambda rnd: [g for g in reaching(rnd) if g["winner"]["win_prob"] > 0.5]
        self.assertLessEqual(len(reaching(3)), limits["16"] + len(natural(3)))
        self.assertLessEqual(len(reaching(4)), limits["8"] + len(natural(4)))
        self.assertLessEqual(len(reaching(2)), limits["32"] + len(natural(2)))

    def test_later_rounds_do_not_let_a_few_games_of_one_pairing_all_go_the_same_way(self):
        from utility.tournament import _binomial_limits
        entries = [{"worse": 1, "teams": [{"seed": 2}, {"seed": 7}]} for _ in range(2)] + [{"worse": 1, "teams": [{"seed": 3}, {"seed": 11}]} for _ in range(3)]
        limits = _binomial_limits(entries, {"2-7": 0.31, "3-11": 0.36})
        self.assertEqual(limits["2-7"][1], 1)       # two 7s do not both beat two 2s in a typical year
        self.assertEqual(limits["3-11"][1], 2)      # and three 11s do not all beat three 3s
        self.assertEqual(_binomial_limits(entries[:1], {"2-7": 0.31}), {})   # one game has no spread to limit

    def test_no_pairing_sweeps_even_when_every_game_clears_its_threshold(self):
        from utility.tournament import load_calibration
        calibration = load_calibration()
        field, rank = self.field()
        flat = lambda value: {"thresholds": {k: {g: value for g in v} for k, v in calibration["thresholds"].items()},
                              "pair_thresholds": {k: {pair: value for pair in v} for k, v in calibration["pair_thresholds"].items()}}
        limits = calibration["pair_count_limits"]["64"]
        loose = simulate_projection(field, self.predictor(rank), uncertainty={"trials": 1, "calibration": {**calibration, **flat(0.01)}})
        strict = simulate_projection(field, self.predictor(rank), uncertainty={"trials": 1, "calibration": {**calibration, **flat(0.5)}})
        for label, result in (("loose", loose), ("strict", strict)):
            for pairing, (low, high) in limits.items():
                games = [g for g in result["games"] if g["round"] == 1 and "-".join(map(str, sorted(t["seed"] for t in g["teams"]))) == pairing]
                upsets = [g for g in games if g["upset"]]
                natural = [g for g in upsets if max(g["teams"], key=lambda t: t["seed"])["win_prob"] > 0.5]
                self.assertLessEqual(len(upsets), high + len(natural), (label, pairing))
                if label == "strict":
                    plausible = [g for g in games if max(g["teams"], key=lambda t: t["seed"])["win_prob"] >= 0.6 * 0.5]
                    self.assertEqual(len(upsets), len(natural), (label, pairing))

    def test_final_four_and_title_follow_the_model_not_the_thresholds(self):
        field, rank = self.field()
        result = simulate_projection(field, self.predictor(rank), uncertainty={})
        for game in result["games"]:
            if game["round"] >= 5:
                a, b = game["teams"]
                self.assertEqual(game["winner"]["team"], a["team"] if a["win_prob"] >= 0.5 else b["team"])

    def test_thresholds_fall_as_the_seed_gap_widens(self):
        from utility.tournament import load_calibration, upset_threshold
        calibration = load_calibration()
        values = [upset_threshold(calibration, 1, gap) for gap in (5, 7, 9, 11, 13, 15)]
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertTrue(all(0 < v <= 0.5 for v in values))
        self.assertGreaterEqual(values[-1], 0.35)  # Opening-weekend underdogs still need competitive odds.
        self.assertGreater(values[0], 0.3)

    def test_bracket_has_realistic_upsets_by_seed_pairing(self):
        field, rank = self.field()
        result = simulate_projection(field, self.predictor(rank), uncertainty={})
        first = [g for g in result["games"] if g["round"] == 1]
        upsets = [g for g in first if g.get("upset")]
        self.assertTrue(4 <= len(upsets) <= 13)
        self.assertTrue(any(g["upset"] and g["winner"]["seed"] in (9, 10, 11, 12) for g in first))
        self.assertEqual(len(result["games"]), 75)
        # No pairing sweeps, and the classic 6-11 always splits at least once and never goes 4-0.
        from utility.tournament import load_calibration
        limits = load_calibration()["pair_count_limits"]["64"]
        for pairing, (low, high) in limits.items():
            games = [g for g in first if "-".join(map(str, sorted(t["seed"] for t in g["teams"]))) == pairing]
            count = sum(bool(g["upset"]) for g in games)
            natural = sum(1 for g in games if g["upset"] and max(g["teams"], key=lambda t: t["seed"])["win_prob"] > 0.5)
            self.assertLessEqual(count, high + natural, pairing)

    def test_without_guards_every_pairing_obeys_its_own_threshold_exactly(self):
        from utility.tournament import load_calibration, upset_threshold
        calibration = {**load_calibration(), "upset_range_per_round": {}, "pair_count_limits": {}, "pair_rates": {}, "double_digit_limits": {}}
        field, rank = self.field()
        result = simulate_projection(field, self.predictor(rank), uncertainty={"calibration": calibration})
        for game in (g for g in result["games"] if g["round"] == 1):
            seeds = sorted(t["seed"] for t in game["teams"])
            worse = max(game["teams"], key=lambda t: t["seed"])
            threshold = upset_threshold(calibration, 1, seeds[1] - seeds[0], seeds[0], seeds[1])
            if abs(worse["win_prob"] - threshold) < 0.001:
                continue                                                    # win_prob is rounded to 3 places
            self.assertEqual(bool(game["upset"]), worse["win_prob"] >= threshold, (seeds, worse["win_prob"], threshold))

    def test_chalk_mode_never_picks_a_worse_team(self):
        field, rank = self.field()
        chalk = simulate_projection(field, self.predictor(rank), uncertainty={"use_thresholds": False, "trials": 1})
        for game in chalk["games"]:
            a, b = game["teams"]
            self.assertEqual(game["winner"]["team"], a["team"] if a["win_prob"] >= 0.5 else b["team"])

    def test_title_odds_are_a_probability_distribution(self):
        field, rank = self.field()
        result = simulate_projection(field, self.predictor(rank), uncertainty={"trials": 600})
        odds = result["odds"]
        self.assertAlmostEqual(sum(row["champion"] for row in odds), 1.0, places=2)
        self.assertEqual(len(odds), 76)
        for row in odds:
            self.assertGreaterEqual(row["second_round"], row["sweet_16"])
            self.assertGreaterEqual(row["sweet_16"], row["elite_8"])
            self.assertGreaterEqual(row["elite_8"], row["final_four"])
            self.assertGreaterEqual(row["final_four"], row["champion"])
        favorites = [row for row in odds if row["seed"] == 1]
        underdogs = [row for row in odds if row["seed"] == 16 and row["opening_round"] is None]
        self.assertTrue(all(row["second_round"] > 0.85 for row in favorites))
        self.assertTrue(all(row["second_round"] < 0.15 for row in underdogs))
        self.assertEqual(simulate_projection(field, self.predictor(rank), uncertainty={"trials": 600})["odds"], odds)


class CalibrationFileTests(unittest.TestCase):
    def setUp(self):
        from utility.tournament import load_calibration
        self.calibration = load_calibration()

    def test_calibration_summarizes_seventeen_tournaments(self):
        c = self.calibration
        self.assertEqual(c["years"][0], 2008)
        self.assertGreaterEqual(c["games"], 1000)
        self.assertTrue(0.12 < c["logistic_slope"] < 0.22)             # about a 8-14 point single-game spread
        self.assertEqual(sorted(c["thresholds"]), sorted(["64", "32", "16", "8", "4", "2"]))
        self.assertTrue(all(0 < m <= 3 for m in c["path_multipliers"].values()))
        self.assertEqual(c["double_digit_limits"]["32"], 3)             # a typical year: up to 3 double-digit seeds reach the Sweet 16,
        self.assertEqual(c["double_digit_limits"]["16"], 1)             # 1 the Elite Eight,
        self.assertEqual(c["double_digit_limits"]["8"], 0)              # and none the Final Four (12 of 16 tournaments had none)
        low, high = c["upset_range_per_round"]["32"]
        self.assertTrue(2 <= low <= 3 and 4 <= high <= 5)          # a typical second round has 3 to 5 upsets, not the record 6
        self.assertLessEqual(c["upset_range_per_round"]["64"][1], 10)

    def test_later_rounds_have_a_threshold_for_each_pairing_not_just_each_seed_gap(self):
        from utility.tournament import upset_threshold
        c = self.calibration
        for key in ("32", "16", "8"):
            self.assertGreater(len(c["pair_thresholds"][key]), 8)
        # 1-9 and 3-11 share a seed gap but not a history: a 9 over a 1 is far rarer than an 11 over a 3.
        self.assertLess(c["pair_rates"]["32"]["1-9"], c["pair_rates"]["32"]["3-11"] - 0.15)
        self.assertGreaterEqual(upset_threshold(c, 2, 8, 3, 11), 0.30)
        # A pairing without history falls back to the round's gap-level threshold.
        better, worse = next((b, w) for b in range(1, 16) for w in range(b + 1, 17) if f"{b}-{w}" not in c["pair_thresholds"]["32"])
        self.assertEqual(upset_threshold(c, 2, worse - better, better, worse), upset_threshold(c, 2, worse - better))
        self.assertTrue(all(0 < t <= 0.5 for t in c["pair_thresholds"]["32"].values()))
        self.assertIn("pairing_rate_error", c["backtest"])
        self.assertLess(c["backtest"]["pairing_rate_error"]["overall"], 0.10)       # the gap-only thresholds scored 0.103

    def test_each_pairing_has_a_typical_count_range_and_no_pairing_sweeps(self):
        limits = self.calibration["pair_count_limits"]["64"]
        self.assertEqual(limits["1-16"], [0, 0])
        low, high = limits["6-11"]
        self.assertGreaterEqual(low, 1)                                  # an 11 beat a 6 in every tournament since 2008...
        self.assertLessEqual(high, 3)                                    # ...but never all four
        for pairing, (low, high) in limits.items():
            self.assertLessEqual(low, high)
            self.assertLess(high, 4 if pairing != "8-9" else 5)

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
        prepared = prepare_years(games)
        self.assertEqual(len(prepared), 16)
        for entry in prepared:
            for region in entry["projection"]["regions"]:
                seeds = sorted(side["seed"] for g in region["games"] for side in (g["top"], g["bottom"]))
                self.assertEqual(seeds, list(range(1, 17)))


if __name__ == "__main__":
    unittest.main()
