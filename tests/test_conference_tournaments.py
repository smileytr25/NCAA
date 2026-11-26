import unittest

import numpy as np

from utility.conference_tournaments import FORMATS, plan, project, simulate

# 2026-27 league sizes (conferences table).
SIZES = {"Big Ten": 18, "ACC": 18, "SEC": 16, "Big 12": 16, "Sun Belt": 14, "Atlantic 10": 14, "Metro": 13, "CAA": 13, "American": 13,
         "Southland": 12, "SWAC": 12, "MAC": 12, "Horizon": 12, "Big West": 12, "Southern": 11, "MVC": 11, "Big Sky": 11, "Big East": 11,
         "WCC": 10, "Patriot League": 10, "Mountain West": 10, "CUSA": 10, "UAC": 9, "Pac 12": 9, "OVC": 9, "NEC": 9, "Big South": 9,
         "America East": 9, "Summit": 8, "MEAC": 8, "Ivy League": 8, "ASUN": 8}


def first_rounds(conference, members, count=2):
    bracket = plan(conference, members)
    rounds = project(bracket, list(range(1, bracket["qualifiers"] + 1)), lambda a, b, home: 0.9 if a < b else 0.1)
    return [[(a[0], b[0]) for a, b in (game["teams"] for game in r["games"])] for r in rounds[:count]], rounds


class ConferenceTournamentTests(unittest.TestCase):
    def test_brackets_match_the_2026_formats(self):
        self.assertEqual(first_rounds("SEC", 16, 3)[0], [[(9, 16), (10, 15), (11, 14), (12, 13)], [(5, 12), (6, 11), (7, 10), (8, 9)],
                                                         [(1, 8), (2, 7), (3, 6), (4, 5)]])
        self.assertEqual(first_rounds("ACC", 18)[0][0], [(10, 15), (11, 14), (12, 13)])               # 15 of 18 qualify
        self.assertEqual(first_rounds("Big Ten", 18, 3)[0][0], [(15, 18), (16, 17)])
        self.assertEqual(first_rounds("SWAC", 12)[0], [[(9, 12), (10, 11)], [(7, 9), (8, 10)]])           # 7 meets the 9/12 winner
        self.assertEqual(first_rounds("Big Sky", 10)[0], [[(7, 8), (9, 10)], [(1, 9), (2, 7), (3, 6), (4, 5)]])
        self.assertEqual(first_rounds("Big East", 11)[0][0], [(6, 11), (7, 10), (8, 9)])
        stepladder, _ = first_rounds("Sun Belt", 14, 6)
        self.assertEqual(stepladder, [[(11, 14), (12, 13)], [(9, 12), (10, 11)], [(7, 10), (8, 9)], [(5, 8), (6, 7)], [(3, 6), (4, 5)], [(1, 4), (2, 3)]])
        # Horizon: everyone plays, then reseeding sends the two lowest winners into an extra game.
        horizon, _ = first_rounds("Horizon", 11, 3)
        self.assertEqual(horizon[1], [(1, 10), (2, 9), (3, 8), (4, 7), (5, 6)])
        self.assertEqual(horizon[2], [(4, 5)])
        self.assertEqual(plan("Ivy League", 8)["qualifiers"], 4)

    def test_every_league_crowns_one_champion_with_every_qualifier_placed_once(self):
        self.assertEqual(set(SIZES), set(FORMATS))
        for conference, members in SIZES.items():
            bracket = plan(conference, members)
            _, rounds = first_rounds(conference, members, 1)
            seen = [seed for r in rounds for game in r["games"] for seed, _ in game["teams"]]
            first_games = {}
            for r in rounds:
                for game in r["games"]:
                    for seed, _ in game["teams"]:
                        first_games.setdefault(seed, r["name"])
            self.assertEqual(sorted(first_games), list(range(1, bracket["qualifiers"] + 1)), conference)
            self.assertEqual(len(rounds[-1]["games"]), 1, conference)
            self.assertEqual(rounds[-1]["name"], "Championship")
            self.assertEqual(len([g for r in rounds for g in r["games"]]), bracket["qualifiers"] - 1, conference)   # one loss each but the champion
            self.assertEqual(rounds[-1]["games"][0]["winner"], 1, conference)                                       # chalk wins chalk

    def test_forced_champion_wins_every_game_it_plays(self):
        bracket = plan("SEC", 16)
        rounds = project(bracket, list(range(1, 17)), lambda a, b, home: 0.9 if a < b else 0.1, champion=12)
        self.assertEqual(rounds[-1]["games"][0]["winner"], 12)
        played = [g for r in rounds for g in r["games"] if 12 in (t for _, t in g["teams"])]
        self.assertEqual(len(played), 5)                                   # round 1 through the final
        self.assertTrue(all(g["winner"] == 12 for g in played))

    def test_simulation_champions_come_from_the_field_and_favor_the_strong(self):
        rng = np.random.default_rng(1)
        bracket = plan("Big East", 11)
        sims = 4000
        strength = np.tile(np.linspace(20, 0, 11), (sims, 1))           # team k is the k+1 seed
        seeded = np.tile(np.arange(11), (sims, 1))
        champions = simulate(bracket, seeded, strength, rng, 0.16, 3.2)
        counts = np.bincount(champions, minlength=11) / sims
        self.assertAlmostEqual(counts.sum(), 1.0)
        self.assertGreater(counts[0], counts[4])
        self.assertGreater(counts[4], counts[10])
        self.assertGreater(counts[0], 0.3)


if __name__ == "__main__":
    unittest.main()
