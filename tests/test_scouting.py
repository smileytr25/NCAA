import unittest

from utility.march_lab import build_march_lab
from tests.test_march_lab import member, ranking, game, SEASON, CUTOFF


def box(gameid='current', day='2026-11-06', **changes):
    row = dict(gameid=gameid, date=day, season=SEASON, team='Sleeper', opponent='Elite',
               team_fgm=26, team_fg3m=12, team_fga=60, team_fg3a=25, team_fta=20, team_ftm=12,
               team_tov=8, team_orb=15, team_drb=24, team_ast=20, team_stl=9, team_blk=5, team_poss=70, team_pts=76,
               opponent_fgm=25, opponent_fg3m=5, opponent_fga=65, opponent_fg3a=25,
               opponent_ast=12, opponent_stl=4, opponent_blk=2, opponent_poss=70, opponent_pts=73, opponent_fta=12, opponent_ftm=4, opponent_tov=15, opponent_orb=7, opponent_drb=20)
    return dict(row, **changes)


def build(boxes=(), games=None, kp=None, upcoming=()):
    return build_march_lab([member('Sleeper'), member('Elite', 'ACC')],
        games if games is not None else [game(gameid='current', date='2026-11-06')], [], list(boxes),
        kp if kp is not None else [ranking('Sleeper', 40, off_rating_rank=18, def_rating_rank=140, tempo=77),
                                   ranking('Elite', 3, off_rating_rank=5, def_rating_rank=8, tempo=68)],
        [], list(upcoming), [], SEASON, CUTOFF)


from utility.march_lab import _profile
from utility.scouting import standout_stats, playing_style


def observations(row):
    return {item['id']: item for item in row['brief']['observations']}


class ScoutingEvidenceTests(unittest.TestCase):
    def test_selection_totals_match_ordering(self):
        result = build([box()])
        row = result['games'][0]
        self.assertAlmostEqual(sum(p['points'] for p in row['selection']['components']), row['study_score'])
        self.assertEqual(row['study_score'], row['brief']['selection']['total'])

    def test_game_baseline_excludes_same_day_and_future(self):
        previous = [box(f'old{i}', f'2026-11-0{i+1}', team_fg3m=4, team_fg3a=20) for i in range(3)]
        result = build([box(), *previous, box('same', team_fg3m=20), box('future', '2026-11-08', team_fg3m=20)])
        note = observations(result['games'][0])['game-three_pct']
        self.assertEqual(note['values']['Sleeper'], 48)
        self.assertIn('Sleeper: 20.0 across 3 box-score games strictly before 2026-11-06', note['baseline'])
        self.assertTrue(note['result_sensitive'])

    def test_home_box_orientation_is_preserved(self):
        original = box()
        home = dict(original, team='Elite', opponent='Sleeper')
        for key, value in original.items():
            if key.startswith('team_'):
                home[key.replace('team_', 'opponent_', 1)] = value
            elif key.startswith('opponent_'):
                home[key.replace('opponent_', 'team_', 1)] = value
        a = observations(build([original])['games'][0])
        b = observations(build([home])['games'][0])
        self.assertEqual(a, b)
        self.assertEqual(a['game-three_pct']['values'], {'Sleeper': 48, 'Elite': 20})

    def test_expanded_rates_use_measured_numerators_and_denominators(self):
        p = _profile([box()])
        self.assertAlmostEqual(p['assist_rate'], 100*20/26, places=2)
        self.assertAlmostEqual(p['steal_rate'], 100*9/70, places=2)
        self.assertAlmostEqual(p['block_rate'], 100*5/40, places=2)
        self.assertAlmostEqual(p['two_pct'], 100*14/35, places=2)
        self.assertAlmostEqual(p['true_shooting'], 100*76/(2*(60+.475*20)), places=2)
        self.assertAlmostEqual(p['allowed_fta_rate'], 100*12/65, places=2)

    def test_missing_fields_are_not_invented(self):
        p = _profile([box(team_ast=None, team_stl=None, team_blk=None, team_pts=None)])
        for key in ('assist_rate', 'steal_rate', 'block_rate', 'true_shooting'):
            self.assertIsNone(p[key])
        notes = standout_stats('Sleeper', p, {'Sleeper': p}, CUTOFF)
        self.assertFalse({'assist_rate','steal_rate','block_rate','true_shooting'} & {n['id'] for n in notes})
        row = build()['games'][0]
        self.assertIn('pending', row['brief']['coverage'])
        self.assertFalse(any(n['result_sensitive'] for n in row['brief']['observations']))

    def test_both_statistical_tails_rank_above_middle_values(self):
        peers = {str(i): dict(games=6, field_goal_attempts=300, efg=40+i*2) for i in range(10)}
        low = standout_stats('Low', peers['0'], peers, CUTOFF)[0]
        middle = standout_stats('Middle', peers['5'], peers, CUTOFF)[0]
        high = standout_stats('High', peers['9'], peers, CUTOFF)[0]
        self.assertEqual(low['percentile'], 5)
        self.assertEqual(high['percentile'], 95)
        self.assertGreater(low['salience'], middle['salience'])
        self.assertGreater(high['salience'], middle['salience'])

    def test_sample_gates_and_shrinkage(self):
        peers = {str(i): dict(games=6, field_goal_attempts=300, efg=40+i*2) for i in range(10)}
        early = standout_stats('Early', dict(peers['9'], games=1), peers, CUTOFF)[0]
        established = standout_stats('Established', peers['9'], peers, CUTOFF)[0]
        self.assertIsNone(early['percentile'])
        self.assertLess(early['salience'], established['salience'])
        sparse = standout_stats('Sparse', peers['9'], {'one': peers['0']}, CUTOFF)[0]
        self.assertIsNone(sparse['percentile'])
        self.assertEqual(standout_stats('Tiny', dict(peers['9'], field_goal_attempts=5), peers, CUTOFF), [])

    def test_styles_follow_pace_shot_mix_and_rank_split(self):
        ratings = {str(i): dict(tempo=60+i*2) for i in range(10)}
        fast = playing_style(dict(tempo=78, off_rating_rank=10, def_rating_rank=100),
            dict(games=1, three_rate=45, field_goal_attempts=60), ratings)
        self.assertIn('Fast pace', fast['labels'])
        self.assertIn('Three-point heavy', fast['labels'])
        self.assertIn('Offense-led ratings', fast['labels'])
        self.assertTrue(fast['early_sample'])
        slow = playing_style(dict(tempo=60, off_rating_rank=100, def_rating_rank=10),
            dict(games=4, three_rate=20, field_goal_attempts=240), ratings)
        self.assertIn('Deliberate pace', slow['labels'])
        self.assertIn('Two-point heavy', slow['labels'])
        self.assertIn('Defense-led ratings', slow['labels'])
        self.assertFalse(slow['early_sample'])

    def test_briefs_have_plain_observations_and_film_team_profiles(self):
        result = build([box()])
        sleeper = next(row for row in result['teams'] if row['team'] == 'Sleeper')
        for row in (sleeper, result['games'][0]):
            self.assertTrue(row['brief']['observations'])
            self.assertNotIn('cases', row['brief'])
            self.assertTrue(all('question' not in n and 'lenses' not in n for n in row['brief']['observations']))
        self.assertEqual(result['games'][0]['team_profiles']['Sleeper']['kenpom_rank'], 40)
        self.assertTrue(result['games'][0]['team_profiles']['Sleeper']['style']['labels'])
        notes = observations(result['games'][0])
        self.assertIn('tempo', notes)
        self.assertNotIn('game-allowed_three_pct', notes)
        self.assertTrue(any(not n['result_sensitive'] for n in notes.values()))
