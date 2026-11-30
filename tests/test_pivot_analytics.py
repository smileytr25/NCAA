import json
import unittest
from pathlib import Path

from utility.pivot_analytics import keys_to_game, snapshots

FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'espn'


def _game(event='401909771'):
    payload = json.loads((FIXTURES / f'{event}.json').read_text())
    sides = json.loads((FIXTURES / f'{event}.inputs.json').read_text())['espn_sides']
    names = {}
    for competitor in payload['header']['competitions'][0]['competitors']:
        names[competitor['homeAway']] = sides[str(competitor['team']['id'])]
    roster = {}
    for group in payload['boxscore']['players']:
        side = 'away' if sides[str(group['team']['id'])] == names['away'] else 'home'
        for athlete in group['statistics'][0]['athletes']:
            person = athlete['athlete']
            roster[str(person['id'])] = dict(name=person['displayName'], short=person.get('shortName'), side=side)
    return payload, sides, names, roster


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        self.payload, self.sides, self.names, self.roster = _game()
        self.snaps = snapshots(self.payload, self.sides, self.names['away'], self.names['home'], self.roster)

    def test_checkpoints_through_the_game(self):
        self.assertGreater(len(self.snaps), 15)
        self.assertEqual([s['t'] for s in self.snaps], sorted(s['t'] for s in self.snaps))
        last = self.snaps[-1]['teams']
        final = {c['homeAway']: int(c['score']) for c in self.payload['header']['competitions'][0]['competitors']}
        self.assertEqual((last['away']['line']['pts'], last['home']['line']['pts']), (final['away'], final['home']))
        zones = last['away']['zones']
        self.assertEqual(sum(zones[z]['att'] for z in ('rim', 'short_mid', 'long_two', 'three')), last['away']['line']['fga'])
        self.assertLessEqual(zones['corner_three']['att'] + zones['above_break_three']['att'], zones['three']['att'])

    def test_no_snapshot_uses_later_plays(self):
        """A mid-game snapshot is the same whether or not the rest of the game exists yet."""
        middle = self.snaps[len(self.snaps) // 2]
        plays = self.payload['plays']
        cut = next(i for i, play in enumerate(plays) if str(play.get('id')) == middle['id'])
        partial = dict(self.payload, plays=plays[:cut + 1])
        again = {s['id']: s for s in snapshots(partial, self.sides, self.names['away'], self.names['home'], self.roster)}
        self.assertIn(middle['id'], again)
        for side in ('away', 'home'):
            for key in ('line', 'factors', 'zones', 'droughts'):
                self.assertEqual(again[middle['id']]['teams'][side][key], middle['teams'][side][key], (side, key))


class KeysTest(unittest.TestCase):
    def test_keys_pair_strengths_with_the_opponent(self):
        season = dict(
            teams=dict(
                away=dict(games=6, offense=dict(efg=0.50, tov=0.17, orb=0.40, ftr=0.30, three_rate=0.38, three_pct=0.34),
                          defense=dict(efg=0.50, tov=0.17, orb=0.30, ftr=0.30, three_rate=0.38), kenpom=dict(tempo=74)),
                home=dict(games=6, offense=dict(efg=0.50, tov=0.17, orb=0.29, ftr=0.30, three_rate=0.50, three_pct=0.37),
                          defense=dict(efg=0.50, tov=0.24, orb=0.36, ftr=0.30, three_rate=0.38), kenpom=dict(tempo=66))),
            players={'7': dict(games=6, ppg=18.5, ts=0.61, high=30)}, roster_side={'7': 'away'}, names={'7': 'Ray One'})
        keys = keys_to_game(season, dict(away='Away U', home='Home St'))
        away = ' '.join(keys['away'])
        self.assertIn('Crash the glass', away)
        self.assertIn('Feed Ray One: 18.5 points a game', away)
        self.assertEqual(len(keys['away']), 3)
        self.assertTrue(any(k.startswith('Slow it down: Home St plays at 66') for k in keys['home']))
        self.assertEqual(keys_to_game({}, dict(away='A', home='H')), {'away': [], 'home': []})


if __name__ == '__main__':
    unittest.main()
