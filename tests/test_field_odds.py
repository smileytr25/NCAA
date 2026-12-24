import unittest

from utility.field_odds import project_season, simulate_field


def league():
    """Four conferences of eight teams, strongest first in each, with two weeks of games left."""
    teams, remaining, played = [], [], []
    for c in range(4):
        names = [f"C{c}-T{k}" for k in range(8)]
        for k, name in enumerate(names):
            teams.append({"team": name, "conference": f"Conf {c}", "rating": 25 - 4 * k - 3 * c, "tempo": 68})
        for a in range(8):
            for b in range(a + 1, 8):
                (played if (a + b) % 2 else remaining).append((names[a], names[b], True) if (a + b) % 2 else (names[a], names[b]))
    return teams, played, remaining


class FieldOddsTests(unittest.TestCase):
    def setUp(self):
        self.teams, self.played, self.remaining = league()
        self.field = {"at_large_slots": 4, "opening": {"at-large": 1, "auto": 1}}

    def run_sim(self, **kwargs):
        return simulate_field(self.teams, self.played, self.remaining, conference_games={f"Conf {c}": 14 for c in range(4)},
                              field=self.field, simulations=1500, **kwargs)

    def test_bids_add_up_to_the_slots(self):
        odds = self.run_sim()
        self.assertAlmostEqual(sum(o["auto_bid"] for o in odds.values()), 4, places=6)          # one champion per conference
        self.assertAlmostEqual(sum(o["at_large"] for o in odds.values()), 4, places=6)
        self.assertAlmostEqual(sum(o["field"] for o in odds.values()), 8, places=6)
        self.assertAlmostEqual(sum(o["opening_round"] for o in odds.values()), 4, places=6)     # two games, four teams
        self.assertAlmostEqual(sum(o["round_of_64"] for o in odds.values()), 6, places=6)        # the two winners stay
        for o in odds.values():
            self.assertAlmostEqual(o["field"], o["auto_bid"] + o["at_large"], places=9)
            self.assertLessEqual(o["round_of_64"], o["field"] + 1e-9)

    def test_stronger_teams_are_likelier_to_get_in(self):
        odds = self.run_sim()
        for c in range(4):
            chances = [odds[f"C{c}-T{k}"]["field"] for k in range(8)]
            self.assertGreater(chances[0], chances[3])
            self.assertGreater(chances[3], chances[7])
            self.assertGreater(odds[f"C{c}-T0"]["auto_bid"], odds[f"C{c}-T7"]["auto_bid"])

    def test_a_recorded_champion_keeps_its_bid(self):
        odds = self.run_sim(champions={"Conf 3": "C3-T6"})
        self.assertEqual(odds["C3-T6"]["auto_bid"], 1.0)
        self.assertEqual(sum(odds[f"C3-T{k}"]["auto_bid"] for k in range(8)), 1.0)


class ProjectedSeasonTests(unittest.TestCase):
    def setUp(self):
        self.teams, self.played, self.remaining = league()
        self.games = {f"Conf {c}": 14 for c in range(4)}

    def test_standings_seed_the_tournament_and_its_champion_is_the_bid(self):
        out = project_season(self.teams, self.played, self.remaining, conference_games=self.games)
        for c in range(4):
            league_ = out["conferences"][f"Conf {c}"]
            self.assertEqual(league_["standings"][0], f"C{c}-T0")                  # the best team finishes first
            final = league_["rounds"][-1]["games"][0]
            self.assertEqual(league_["champion"], final["winner"])                 # the bracket's winner is the champion
            self.assertTrue(out["teams"][league_["champion"]]["conference_champion"])
        champions = [name for name, p in out["teams"].items() if p["conference_champion"]]
        self.assertEqual(len(champions), 4)

    def test_profiles_carry_the_season_and_the_conference_tournament(self):
        out = project_season(self.teams, self.played, self.remaining, conference_games=self.games)
        best, worst = out["teams"]["C0-T0"], out["teams"]["C3-T7"]
        self.assertAlmostEqual(sum(best["conference_record"]), 14, places=6)       # the full league schedule
        tournament_games = sum(best["record"]) - sum(best["regular_season_record"])
        self.assertGreaterEqual(tournament_games, 1)                                 # its conference tournament games count
        self.assertGreater(best["wab"], worst["wab"])
        self.assertLess(best["selection_rank"], worst["selection_rank"])
        ranks = sorted(p["selection_rank"] for p in out["teams"].values())
        self.assertEqual(ranks, list(range(1, 33)))

    def test_profiles_carry_the_team_sheet_the_seed_list_uses(self):
        out = project_season(self.teams, self.played, self.remaining, conference_games=self.games)
        best, worst = out["teams"]["C0-T0"], out["teams"]["C3-T7"]
        self.assertLess(best["sor_rank"], worst["sor_rank"])
        self.assertGreater(best["q12_wins"], worst["q12_wins"])
        self.assertGreaterEqual(best["q12_wins"], best["q1_wins"])
        self.assertGreater(best["seed_score"], worst["seed_score"])
        self.assertEqual(sorted(p["sor_rank"] for p in out["teams"].values()), list(range(1, 33)))

    def test_net_is_estimated_until_published_then_blended_in(self):
        estimated = project_season(self.teams, self.played, self.remaining, conference_games=self.games)["teams"]
        self.assertTrue(all(p["net_now_estimated"] for p in estimated.values()))
        self.assertEqual(sorted(p["projected_net"] for p in estimated.values()), list(range(1, 33)))
        self.assertLess(estimated["C0-T0"]["projected_net"], estimated["C3-T7"]["projected_net"])
        # A published NET that moves the weakest team to first (everyone else down one): it shows as today's NET, and
        # pulls the Selection Sunday NET toward it by the share of the season played (about half here), not all the way.
        order = sorted(estimated, key=lambda n: estimated[n]["projected_net"])
        published = {name: rank for rank, name in enumerate([order[-1]] + order[:-1], 1)}
        blended = project_season(self.teams, self.played, self.remaining, conference_games=self.games, net=published)["teams"]
        weakest = "C3-T7"
        self.assertFalse(blended[weakest]["net_now_estimated"])
        self.assertEqual(blended[weakest]["net_now"], 1)
        self.assertLess(blended[weakest]["projected_net"], estimated[weakest]["projected_net"])
        self.assertGreater(blended[weakest]["projected_net"], 1)

    def test_neutral_floors_take_away_home_court(self):
        # One more non-conference game: its home side banks more expected wins than on a neutral floor.
        remaining = self.remaining + [("C0-T3", "C1-T3")]
        home = project_season(self.teams, self.played, remaining, conference_games=self.games)
        neutral = project_season(self.teams, self.played, remaining, conference_games=self.games, neutral={("C0-T3", "C1-T3")})
        self.assertGreater(home["teams"]["C0-T3"]["regular_season_record"][0], neutral["teams"]["C0-T3"]["regular_season_record"][0])

    def test_champions_spread_across_seed_lines_as_the_odds_expect(self):
        # Equal title odds within each league: every seed line is as likely as any other, so the 16 leagues'
        # champions should not all be No. 1 seeds.
        teams = [{"team": f"L{c}-T{k}", "conference": f"L{c}", "rating": 10 - k * 0.1, "tempo": 68} for c in range(16) for k in range(8)]
        odds = {t["team"]: 1 / 8 for t in teams}
        out = project_season(teams, [], [], conference_games={f"L{c}": 14 for c in range(16)}, title_odds=odds)
        seeds = [out["conferences"][f"L{c}"]["standings"].index(out["conferences"][f"L{c}"]["champion"]) + 1 for c in range(16)]
        self.assertEqual(sum(s == 1 for s in seeds), 2)                  # 1/8 of 16 leagues
        self.assertEqual(sum(s >= 4 for s in seeds), 10)                 # seeds 4-8 hold 5/8 of the odds
        for c in range(16):
            final = out["conferences"][f"L{c}"]["rounds"][-1]["games"][0]
            self.assertEqual(final["winner"], out["conferences"][f"L{c}"]["champion"])

    def test_a_crowned_champion_keeps_its_bid(self):
        out = project_season(self.teams, self.played, self.remaining, conference_games=self.games, champions={"Conf 2": "C2-T5"})
        self.assertEqual(out["conferences"]["Conf 2"]["champion"], "C2-T5")
        self.assertTrue(out["conferences"]["Conf 2"]["recorded"])
        self.assertEqual(out["conferences"]["Conf 2"]["rounds"][-1]["games"][0]["winner"], "C2-T5")


if __name__ == "__main__":
    unittest.main()


class CommitteeTests(unittest.TestCase):
    def test_net_torvik_ap_and_schedule_each_influence_quality(self):
        import numpy as np
        from utility.field_odds import committee_quality
        eff = np.array([20.0])
        baseline = committee_quality([{}], eff, None)[0]
        for row, net, sos in [({}, 4, None), ({"trank": 4}, None, None),
                              ({"ap_rank": 4}, None, None), ({}, None, 4)]:
            self.assertLess(committee_quality([row], eff, net, sos)[0], baseline)
        for ignored in ({"ap_rank": 32}, {"trank": 3, "trank_age": 30}):
            self.assertEqual(committee_quality([ignored], eff, None)[0], baseline)

    def test_completed_league_is_not_played_twice(self):
        teams, played, remaining = league()
        p = project_season(teams, played, remaining, champions={"Conf 0":"C0-T0"})
        for k in range(8):
            team = p["teams"][f"C0-T{k}"]
            self.assertEqual(team["record"], team["regular_season_record"])
            self.assertIsNone(team["projected_tournament_wins"])
