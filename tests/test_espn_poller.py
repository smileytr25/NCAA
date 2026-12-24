import subprocess
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from utility import espn_poller


class EspnPollerTests(unittest.TestCase):
    def refresh(self, responses, failure=None):
        connection = MagicMock()
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.side_effect = responses
        with patch.object(espn_poller, '_ensure_schema'), \
                patch.object(espn_poller, 'get_db_connection', return_value=connection), \
                patch.object(espn_poller.subprocess, 'run', side_effect=failure) as run:
            espn_poller.refresh_if_due()
        connection.close.assert_called_once()
        return connection, run

    def test_another_worker_holds_lock(self):
        _, run = self.refresh([(False,)])
        run.assert_not_called()

    def test_recent_attempt_survives_process_restart(self):
        _, run = self.refresh([(True,), (60,)])
        run.assert_not_called()

    def test_due_refresh_runs_recent_importer_with_timeout(self):
        _, run = self.refresh([(True,), None])
        self.assertIn('--recent-scores', run.call_args.args[0])
        self.assertEqual(run.call_args.kwargs['timeout'], 105)
        self.assertEqual(espn_poller.INTERVAL, 120)

    def test_failed_import_does_not_roll_back_cooldown(self):
        connection, run = self.refresh(
            [(True,), (0,)], subprocess.TimeoutExpired('importer', 105))
        run.assert_called_once()
        self.assertEqual(connection.__exit__.call_args.args, (None, None, None))

    def test_status_uses_shared_schedule_and_reports_active_refresh(self):
        connection = MagicMock()
        last = datetime(2026, 11, 2, 19, 0, tzinfo=timezone.utc)
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.side_effect = [(False,), ('espn_poll_state',), (last, last, True, None)]
        with patch.object(espn_poller, 'get_db_connection', return_value=connection):
            status = espn_poller.polling_status()
        self.assertTrue(status['updating'])
        self.assertEqual(status['next_update_at'], '2026-11-02T19:02:00+00:00')
        self.assertEqual(status['interval_seconds'], 120)
        self.assertTrue(status['succeeded'])
        self.assertEqual(status['last_success_at'], last.isoformat())
        connection.close.assert_called_once()

    def test_failed_refresh_keeps_the_previous_success_timestamp(self):
        connection = MagicMock()
        last_success = datetime(2026, 11, 2, 19, 0, tzinfo=timezone.utc)
        failed = datetime(2026, 11, 2, 19, 2, tzinfo=timezone.utc)
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.side_effect = [(True,), ('espn_poll_state',), (failed, failed, False, last_success)]
        with patch.object(espn_poller, 'get_db_connection', return_value=connection):
            status = espn_poller.polling_status()
        self.assertFalse(status['succeeded'])
        self.assertEqual(status['last_success_at'], last_success.isoformat())
        self.assertEqual(status['last_completed_at'], failed.isoformat())

    def test_status_before_first_run_is_active(self):
        connection = MagicMock()
        connection.cursor.return_value.__enter__.return_value.fetchone.side_effect = [(True,), (None,)]
        with patch.object(espn_poller, 'get_db_connection', return_value=connection):
            status = espn_poller.polling_status()
        self.assertIsNone(status['next_update_at'])
        self.assertTrue(status['enabled'])


if __name__ == '__main__':
    unittest.main()
