"""Officials: what ESPN's summary gives, the ridge fit's recovery of real effects, and how crews are described."""
import random
import unittest

from utility.officials import crew, extract, fit, per_forty


def payload(completed=True, officials=('A Ref', 'B Ref', 'C Ref'), periods=2):
    team = lambda espn_id, side, fouls, fta: dict(team=dict(id=espn_id), homeAway=side, statistics=[
        dict(name='fouls', displayValue=str(fouls)), dict(name='freeThrowsMade-freeThrowsAttempted', displayValue=f'10-{fta}')])
    return dict(header=dict(competitions=[dict(status=dict(type=dict(completed=completed)),
                                               competitors=[dict(linescores=[{}] * periods), dict(linescores=[{}] * periods)])]),
                gameInfo=dict(officials=[dict(fullName=name) for name in officials]),
                boxscore=dict(teams=[team('1', 'away', 18, 20), team('2', 'home', 15, 25)]))


class ExtractTests(unittest.TestCase):
    def test_reads_officials_fouls_free_throws_and_periods(self):
        row = extract(payload(periods=3), {'1': 'Elon', '2': 'Duke'}, 'Elon', 'Duke')
        self.assertEqual(row, dict(officials=['A Ref', 'B Ref', 'C Ref'], away_fouls=18, home_fouls=15, away_fta=20,
                                   home_fta=25, periods=3))

    def test_unfinished_games_or_missing_crews_give_nothing(self):
        self.assertIsNone(extract(payload(completed=False), {}, 'Elon', 'Duke'))
        self.assertIsNone(extract(payload(officials=()), {}, 'Elon', 'Duke'))

    def test_overtime_is_scaled_to_forty_minutes(self):
        self.assertEqual(per_forty(36, 2), 36)
        self.assertAlmostEqual(per_forty(45, 3), 40.0)


class FitTests(unittest.TestCase):
    def test_recovers_a_planted_official_effect_net_of_team_habits(self):
        rng = random.Random(3)
        teams = [f'T{i}' for i in range(40)]
        team_effect = {t: rng.gauss(0, 2) for t in teams}
        team_effect['T0'] = 6.0  # A foul-prone team...
        officials = [f'O{i}' for i in range(30)]
        official_effect = {o: 0.0 for o in officials}
        official_effect['O1'] = 3.0  # ...and one whistle-happy official.
        games = []
        for _ in range(2500):
            a, h = rng.sample(teams, 2)
            crew_names = rng.sample(officials, 3)
            if rng.random() < 0.3:
                a = 'T0'
                crew_names = ['O2'] + rng.sample([o for o in officials if o != 'O2'], 2)  # O2 often works T0's games.
            total = 36 + team_effect[a] + team_effect[h] + sum(official_effect[o] for o in crew_names) + rng.gauss(0, 4)
            games.append(dict(away_team=a, home_team=h, officials=crew_names, away_fouls=round(total / 2),
                              home_fouls=round(total) - round(total / 2), periods=2))
        model = fit(games)
        self.assertGreater(model['officials']['O1']['effect'], 2.0)
        self.assertLess(abs(model['officials']['O2']['effect']), 1.0)  # Not blamed for T0's fouling.
        self.assertLess(model['holdout_rmse'], model['holdout_rmse_teams_only'])

    def test_too_few_games_fit_nothing(self):
        self.assertIsNone(fit([dict(away_team='A', home_team='B', officials=['X'], away_fouls=10, home_fouls=10)] * 10))


class CrewTests(unittest.TestCase):
    def test_a_crew_total_needs_every_official_rated(self):
        ratings = {'A': dict(games=30, fouls_above_average=1.24, fta_above_average=2.0),
                   'B': dict(games=25, fouls_above_average=0.51, fta_above_average=-1.0),
                   'C': dict(games=4, fouls_above_average=5.0, fta_above_average=5.0)}
        full = crew(ratings, ['A', 'B'])
        self.assertEqual((full['crew_fouls_above_average'], full['crew_fta_above_average']), (1.7, 1.0))
        partial = crew(ratings, ['A', 'C', 'Nobody'])
        self.assertIsNone(partial['crew_fouls_above_average'])
        self.assertEqual([o['fouls_above_average'] for o in partial['officials']], [1.2, None, None])


if __name__ == '__main__':
    unittest.main()
