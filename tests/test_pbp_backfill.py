"""Stage 2 play-by-play backfill: aggregates, resumability and line capture.

Runs against the saved ESPN fixtures and a throwaway SQLite database; no network.
"""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from scraper import pbp_backfill
from utility.analytics import build_store
from utility.analytics.aggregates import game_aggregates
from utility.sqlite_compat import Connection

FIXTURES = Path(__file__).resolve().parent / 'fixtures/espn'
EVENTS = sorted(path.name.split('.')[0] for path in FIXTURES.glob('*.inputs.json'))


def fixture(event):
    return json.loads((FIXTURES / f'{event}.json').read_text()), json.loads((FIXTURES / f'{event}.inputs.json').read_text())


class AggregatesTest(unittest.TestCase):
    def test_on_off_matches_stage_one(self):
        for event in EVENTS:
            payload, inputs = fixture(event)
            aggregates = game_aggregates(payload, inputs)
            store = build_store(payload, inputs)
            self.assertEqual(aggregates['game']['status'], 'ok')
            margin = store['final'][store['teams']['away']] - store['final'][store['teams']['home']]
            for team, table in store['tables']['lineups'].items():
                stage_one = {row['player']: row['on'] for row in table['onoff']}
                rows = [row for row in aggregates['players'] if row['team'] == team and row.get('seconds_on')]
                self.assertEqual({row['player'] for row in rows}, set(stage_one))
                for row in rows:
                    self.assertEqual(row['points_for_on'] - row['points_against_on'], stage_one[row['player']]['plus_minus'])
                total = sum(row['points_for_on'] - row['points_against_on'] for row in rows)
                self.assertEqual(total, 5 * (margin if team == store['teams']['away'] else -margin))

    def test_zones_and_points_match_the_final(self):
        for event in EVENTS:
            payload, inputs = fixture(event)
            aggregates = game_aggregates(payload, inputs)
            final = {inputs['game']['away_team']: inputs['game']['away_points'],
                     inputs['game']['home_team']: inputs['game']['home_points']}
            for team, points in final.items():
                self.assertEqual(sum(r['points'] for r in aggregates['players'] if r['team'] == team), points)
            self.assertTrue(all(r['makes'] <= r['attempts'] and r['assisted_makes'] <= r['makes'] for r in aggregates['zones']))

    def test_no_play_by_play_stores_no_rows(self):
        _, inputs = fixture(EVENTS[0])
        aggregates = game_aggregates(None, inputs)
        self.assertEqual(aggregates['game']['status'], 'no_pbp')
        self.assertEqual((aggregates['players'], aggregates['zones'], aggregates['pairs']), ([], [], []))


class BackfillTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        path = Path(self.directory.name) / 'work.sqlite'
        raw = sqlite3.connect(path)
        raw.executescript('''
            CREATE TABLE games (gameid TEXT, date DATE, season TEXT, away_team TEXT, home_team TEXT,
                away_points INTEGER, home_points INTEGER);
            CREATE TABLE game_broadcasts (source TEXT, source_event_id TEXT, season TEXT, game_date DATE,
                away_team TEXT, home_team TEXT, is_final BOOLEAN, away_points INTEGER, home_points INTEGER,
                neutral_site BOOLEAN);
            CREATE VIEW display_games AS SELECT * FROM games;
            CREATE VIEW display_broadcasts AS SELECT * FROM game_broadcasts;
            CREATE TABLE name_mappings (source_name TEXT, canonical_name TEXT, mapping_type TEXT);
            CREATE TABLE players_box (gameid TEXT, date DATE, team TEXT, player TEXT, role TEXT, mp REAL);
        ''')
        self.payloads = {}
        for event in EVENTS:
            payload, inputs = fixture(event)
            game = inputs['game']
            self.payloads[event] = payload
            raw.execute('INSERT INTO games VALUES (?, ?, ?, ?, ?, ?, ?)', (game['gameid'], game['date'], game['season'],
                        game['away_team'], game['home_team'], game['away_points'], game['home_points']))
            raw.execute('INSERT INTO game_broadcasts VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)', (
                'espn', event, game['season'], game['date'], game['away_team'], game['home_team'], game['away_points'],
                game['home_points'], game['neutral_site']))
            for team, rows in inputs['player_games'].items():
                for row in rows:
                    if row['gameid'] == game['gameid']:
                        raw.execute('INSERT INTO players_box VALUES (?, ?, ?, ?, ?, ?)',
                                    (row['gameid'], row['date'], team, row['player'], row.get('role'), row.get('mp')))
        raw.commit()
        raw.close()
        self.db = Connection(path)
        self.fetches = []

    def tearDown(self):
        self.db.close()
        self.directory.cleanup()

    def fetch(self, event):
        self.fetches.append(event)
        return self.payloads[event], None

    def count(self, table):
        with self.db.cursor() as cursor:
            cursor.execute(f'SELECT COUNT(*) FROM {table}')
            return cursor.fetchone()[0]

    def test_backfill_is_resumable(self):
        result = pbp_backfill.run(self.db, season='2026-27', fetch=self.fetch, log=lambda *_: None)
        self.assertEqual(result['counts'], {'ok': len(EVENTS)})
        self.assertEqual(self.count('pbp_games'), len(EVENTS))
        rows = {t: self.count(t) for t in ('pbp_player_games', 'pbp_player_zones', 'pbp_pair_games', 'game_lines')}
        self.assertTrue(all(rows.values()))
        again = pbp_backfill.run(self.db, season='2026-27', fetch=self.fetch, log=lambda *_: None)
        self.assertEqual((again['processed'], len(self.fetches)), (0, len(EVENTS)))
        self.assertEqual({t: self.count(t) for t in rows}, rows)

    def test_game_cap_and_failed_fetch_retry(self):
        first = pbp_backfill.run(self.db, season='2026-27', max_games=1, fetch=lambda e: (None, 'HTTP 503'),
                                 log=lambda *_: None)
        self.assertEqual((first['processed'], first['remaining']), (1, len(EVENTS) - 1))
        second = pbp_backfill.run(self.db, season='2026-27', fetch=self.fetch, log=lambda *_: None)
        self.assertEqual(second['counts'], {'ok': len(EVENTS)})  # The failed game is retried.

    def test_pregame_line_is_never_overwritten(self):
        event = EVENTS[0]
        game = dict(espn_event_id=event, gameid='g', date='2026-11-02')
        with self.db.cursor() as cursor:
            pbp_backfill.install(self.db)
            pbp_backfill.write_lines(cursor, game, [dict(provider='Draft Kings', spread=-3.0, total=150.0)],
                                     captured_pregame=True)
        self.db.commit()
        pbp_backfill.run(self.db, season='2026-27', fetch=self.fetch, log=lambda *_: None)
        with self.db.cursor() as cursor:
            cursor.execute("SELECT spread, captured_pregame FROM game_lines WHERE espn_event_id=%s AND provider='Draft Kings'",
                           (event,))
            self.assertEqual(cursor.fetchone(), (-3.0, True))


if __name__ == '__main__':
    unittest.main()


class EasternDayTests(unittest.TestCase):
    """ESPN files games by Eastern date; a moved game can keep its old date while its tipoff moves."""

    def test_tipoff_times_map_to_the_eastern_date(self):
        from scraper.pbp_backfill import _eastern_day
        self.assertEqual(_eastern_day('2026-11-21T01:00Z'), '2026-11-20')  # 8 PM ET on Nov 20.
        self.assertEqual(_eastern_day('2026-11-21T05:30:00+00:00'), '2026-11-21')  # 12:30 AM ET.
        self.assertEqual(_eastern_day('2026-07-01T03:00Z'), '2026-06-30')  # Daylight time handled.
        self.assertIsNone(_eastern_day(None))
        self.assertIsNone(_eastern_day('not a time'))
