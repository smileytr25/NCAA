"""The desktop app's T-Rank sync: personal storage, only when stale, in season, and never asking twice for a gap."""
from datetime import date
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from utility import torvik_sync
from utility.sqlite_compat import Connection
from utility.torvik import TORVIK_SCHEMA_SQL


def database(directory, seasons=(('2026-27', '2026-11-03', '2027-03-08'),)):
    db = Connection(Path(directory) / 'db.sqlite', personal_path=Path(directory) / 'personal.sqlite')
    with db.cursor() as cursor:
        cursor.execute('CREATE TABLE game_broadcasts (source TEXT, source_event_id TEXT, season TEXT, game_date DATE)')
        cursor.execute(TORVIK_SCHEMA_SQL)
        for season, first, last in seasons:
            cursor.executemany('INSERT INTO game_broadcasts VALUES (%s,%s,%s,%s)',
                               [('espn', f'{season}a', season, first), ('espn', f'{season}b', season, last)])
    db.commit()
    return db


def store(db, days, players_at=None):
    with db.cursor() as cursor:
        for day in days:
            cursor.execute("INSERT INTO torvik_ratings (season, ranking_date, team, source_team) VALUES ('2026-27', %s, 'Duke', 'Duke')", (day,))
        if players_at:
            cursor.execute("""INSERT INTO torvik_players (season, torvik_pid, player, team, source_team, fetched_at)
                VALUES ('2026-27', '1', 'P', 'Duke', 'Duke', %s)""", (players_at,))
    db.commit()


class EnabledTests(unittest.TestCase):
    def test_on_in_the_desktop_app_and_overridable(self):
        with mock.patch.dict(os.environ, {'NCAA_DESKTOP': '1'}, clear=False):
            os.environ.pop('NCAA_TORVIK_SYNC', None)
            self.assertTrue(torvik_sync.enabled())
            with mock.patch.dict(os.environ, {'NCAA_TORVIK_SYNC': '0'}):
                self.assertFalse(torvik_sync.enabled())
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(torvik_sync.enabled())


class PlanTests(unittest.TestCase):
    def test_tables_live_in_the_personal_database(self):
        with tempfile.TemporaryDirectory() as directory:
            db = database(directory)
            torvik_sync.plan(db, date(2026, 11, 10))
            names = {row[0] for row in db.raw.execute("SELECT name FROM personal.sqlite_master WHERE type='table'")}
            main = {row[0] for row in db.raw.execute("SELECT name FROM main.sqlite_master WHERE type='table'")}
            self.assertTrue({'torvik_ratings', 'torvik_players'} <= names)
            self.assertFalse({'torvik_ratings', 'torvik_players'} & main)
            db.close()

    def test_missing_days_today_and_players(self):
        with tempfile.TemporaryDirectory() as directory:
            db = database(directory)
            store(db, ['2026-11-03', '2026-11-05'])
            work = torvik_sync.plan(db, date(2026, 11, 7), unavailable=['2026-11-06'])
            self.assertEqual([d.isoformat() for d in work['backfill']], ['2026-11-04'])
            self.assertTrue(work['today'] and work['players'])
            store(db, ['2026-11-04', '2026-11-07'], players_at='2026-11-07T15:00:00+00:00')
            work = torvik_sync.plan(db, date(2026, 11, 7), unavailable=['2026-11-06'])
            self.assertEqual((work['backfill'], work['today'], work['players']), ([], False, False))
            db.close()

    def test_nothing_out_of_season(self):
        with tempfile.TemporaryDirectory() as directory:
            db = database(directory)
            self.assertIsNone(torvik_sync.plan(db, date(2026, 10, 20)))  # Before the first game.
            self.assertIsNone(torvik_sync.plan(db, date(2027, 4, 20)))  # Well after the last.
            db.close()


class SyncTests(unittest.TestCase):
    def test_runs_only_what_is_stale_and_remembers_gaps(self):
        with tempfile.TemporaryDirectory() as directory:
            db = database(directory)
            store(db, ['2026-11-03'])
            calls = []

            def run(args):
                calls.append(args)
                if '--backfill' in args:  # The time machine has the 4th but not the 5th.
                    store(db, ['2026-11-04'])
                else:
                    store(db, ['2026-11-06'], players_at='2026-11-06T15:00:00+00:00')

            with mock.patch.object(torvik_sync, 'STATE', Path(directory) / 'state.json'), \
                 mock.patch('utility.db.get_db_connection', return_value=db), \
                 mock.patch.object(db, 'close'), mock.patch.object(db, '__exit__', return_value=False, create=True):
                result = torvik_sync.sync_once(today=date(2026, 11, 6), run=run)
                self.assertEqual(calls, [['--backfill', '2026-11-04', '--through', '2026-11-05', '--skip-players'], []])
                self.assertEqual((result['status'], result['backfilled']), ('updated', 1))
                self.assertIn('2026-11-05', torvik_sync._state()['unavailable'])
                calls.clear()
                self.assertEqual(torvik_sync.sync_once(today=date(2026, 11, 6), run=run)['status'], 'current')
                self.assertEqual(calls, [])
            db.close()


if __name__ == '__main__':
    unittest.main()
