from datetime import datetime, timedelta, timezone
import fcntl
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from utility import booklet_worker


class BookletWorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [mock.patch.object(booklet_worker, 'LOCK_PATH', root / 'locks' / 'booklet.lock'),
                        mock.patch.object(booklet_worker, 'STATUS_DIR', root / 'booklets')]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        self.tmp.cleanup()

    def test_a_run_builds_missing_pages_and_records_the_result(self):
        calls = []

        def build(season, log=print):
            calls.append(season)
            return dict(built=3, skipped=120, failed=1)
        status = booklet_worker.run_once('2026-27', build=build)
        self.assertEqual(calls, ['2026-27'])
        self.assertTrue(status['ok'])
        self.assertEqual(status['built'], 3)
        saved = booklet_worker.read_status('2026-27')
        self.assertEqual(saved['built'], 3)
        self.assertIn('finished_at', saved)

    def test_a_failed_build_is_recorded_and_does_not_raise(self):
        def build(season, log=print):
            raise RuntimeError('ESPN unreachable')
        status = booklet_worker.run_once('2026-27', build=build)
        self.assertFalse(status['ok'])
        self.assertIn('ESPN unreachable', booklet_worker.read_status('2026-27')['error'])

    def test_only_one_process_builds_at_a_time(self):
        booklet_worker.LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(booklet_worker.LOCK_PATH, 'w') as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertIsNone(booklet_worker.run_once('2026-27', build=lambda season, log=print: self.fail('built while locked')))

    def test_status_distinguishes_running_stale_and_historical_seasons(self):
        season = '2026-27'
        now = datetime(2026, 12, 24, 2, tzinfo=timezone.utc)
        with mock.patch.object(booklet_worker, 'enabled', return_value=True), \
                mock.patch.object(booklet_worker, 'interval_seconds', return_value=1800):
            self.assertEqual(booklet_worker.updater_status(season, season, now)['state'], 'waiting')
            self.assertEqual(booklet_worker.updater_status('2025-26', season, now)['state'], 'archived')
            with mock.patch.object(booklet_worker, 'read_status', return_value={
                'ok': True, 'finished_at': (now - timedelta(hours=2)).isoformat(),
            }):
                self.assertEqual(booklet_worker.updater_status(season, season, now)['state'], 'stale')
                booklet_worker.LOCK_PATH.parent.mkdir(parents=True)
                with booklet_worker.LOCK_PATH.open('w') as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    self.assertEqual(booklet_worker.updater_status(season, season, now)['state'], 'running')

    def test_on_by_default_and_can_be_turned_off(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('BOOKLET_AUTO_BUILD', None)
            self.assertTrue(booklet_worker.enabled())
        with mock.patch.dict(os.environ, {'BOOKLET_AUTO_BUILD': '0'}):
            self.assertFalse(booklet_worker.enabled())


if __name__ == '__main__':
    unittest.main()
