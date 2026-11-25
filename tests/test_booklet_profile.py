"""Team season profiles for the booklet: season lines, D-I percentiles and the March read."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from utility.analytics import archive, profile

STORE = json.loads(Path('tests/fixtures/analytics/401909771.store.json').read_text())
AWAY, HOME = STORE['teams']['away'], STORE['teams']['home']


def renamed(store, names):
    """The fixture game with its two teams renamed, so one store can stand in for a season of matchups."""
    text = json.dumps(store)
    for old, new in names.items():
        text = text.replace(json.dumps(old)[1:-1], f'@@{new}@@')
    return json.loads(text.replace('@@', ''))


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.db = archive.connect(Path(self.directory.name) / 'analytics.sqlite')
        profile._cache.clear()
        # Five teams, a round robin: every team plays four games against the others.
        self.teams = ['Alpha', 'Bravo', 'Charlie', 'Delta', 'Echo']
        day = 1
        for i, first in enumerate(self.teams):
            for second in self.teams[i + 1:]:
                # The fixture's home team always wins; alternate which side each school takes.
                away, home = (second, first) if day % 2 else (first, second)
                store = renamed(STORE, {AWAY: away, HOME: home})
                archive.save(self.db, dict(gameid=f'g{day}', season='2026-27', date=f'2026-11-{day:02d}', away_team=away,
                                           home_team=home, neutral_site=day % 3 == 0), store)
                day += 1

    def tearDown(self):
        self.db.close()
        self.directory.cleanup()

    def test_every_game_gives_both_teams_a_line(self):
        lines = profile.season_lines(self.db, '2026-27')
        self.assertEqual(sorted(lines), self.teams)
        self.assertTrue(all(len(rows) == 4 for rows in lines.values()))
        line = lines['Alpha'][0]
        self.assertEqual(line['margin'], line['points'] - line['allowed'])
        self.assertIn(line['venue'], ('home', 'away', 'neutral'))
        self.assertTrue(line['players'])

    def test_profile_ranks_against_the_population_and_reads_like_march(self):
        result = profile.team_profile(self.db, '2026-27', 'Alpha',
                                      kenpom=dict(rank=10, off_rank=12, def_rank=30, net=24.0, tempo=67.0),
                                      ranks={archive.team_key('Bravo'): 20, archive.team_key('Charlie'): 80,
                                             archive.team_key('Delta'): 150, archive.team_key('Echo'): 250})
        self.assertEqual(result['games'], 4)
        self.assertEqual(result['population'], 5)
        self.assertTrue(result['ranked'])
        self.assertEqual(sum(result['record']), 4)
        efg = result['measures']['efg']
        self.assertTrue(1 <= efg['rank'] <= 5 and 0 <= efg['pct'] <= 100)
        keys = [item['key'] for item in result['checklist']]
        for key in ('balance', 'trapezoid', 'tov', 'ft', 'close', 'quality'):
            self.assertIn(key, keys)
        balance = next(item for item in result['checklist'] if item['key'] == 'balance')
        self.assertEqual(balance['status'], 'strength')  # Top-25 offense, top-40 defense.
        trapezoid = next(item for item in result['checklist'] if item['key'] == 'trapezoid')
        self.assertEqual(trapezoid['status'], 'watch')  # Needs +25.0 at 67 tempo; +24.0 is within the 2-point band.
        self.assertTrue(result['thesis'].startswith('Alpha (KenPom #10) is '))
        self.assertEqual(sum(result['resume']['tiers']['top 100']), sum(1 for line in result['log'] if line['opponent'] in ('Bravo', 'Charlie')))
        self.assertTrue(result['players'] and all('roles' in row for row in result['players']))
        self.assertIsNotNone(result['formula'])

    def test_too_few_games_skip_percentiles_but_still_profile(self):
        archive.save(self.db, dict(gameid='solo', season='2026-27', date='2026-12-01', away_team='Foxtrot', home_team='Alpha'),
                     renamed(STORE, {AWAY: 'Foxtrot', HOME: 'Alpha'}))
        profile._cache.clear()
        result = profile.team_profile(self.db, '2026-27', 'Foxtrot')
        self.assertEqual(result['games'], 1)
        self.assertFalse(result['ranked'])
        self.assertEqual(result['checklist'], [])
        self.assertIsNone(result['formula'])
        self.assertEqual(profile.team_profile(self.db, '2026-27', 'Nobody')['games'], 0)

    def test_cache_refreshes_when_a_page_changes(self):
        first = profile.season_lines(self.db, '2026-27')
        self.assertIs(first, profile.season_lines(self.db, '2026-27'))
        archive.save(self.db, dict(gameid='late', season='2026-27', date='2026-12-02', away_team='Alpha', home_team='Bravo'),
                     renamed(STORE, {AWAY: 'Alpha', HOME: 'Bravo'}))
        self.assertEqual(len(profile.season_lines(self.db, '2026-27')['Alpha']), 5)

    def test_ordinals(self):
        self.assertEqual([profile.ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22, 101, 111)],
                         ['1st', '2nd', '3rd', '4th', '11th', '12th', '13th', '21st', '22nd', '101st', '111th'])


if __name__ == '__main__':
    unittest.main()
