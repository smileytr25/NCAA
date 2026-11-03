import subprocess
import unittest
from unittest.mock import MagicMock, patch

from utility import espn_poller


class EspnPollerTests(unittest.TestCase):
    def refresh(self, responses, failure=None):
        connection = MagicMock()
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.side_effect = responses
        with patch.object(espn_poller, 'get_db_connection', return_value=connection), \
                patch.object(espn_poller.subprocess, 'run', side_effect=failure) as run:
            espn_poller.refresh_if_due()
        connection.close.assert_called_once()
        return connection, run

    def test_another_worker_holds_lock(self):
        _, run = self.refresh([(False,)])
        run.assert_not_called()

    def test_recent_attempt_survives_process_restart(self):
        _, run = self.refresh([(True,), (True,)])
        run.assert_not_called()

    def test_due_refresh_runs_recent_importer_with_timeout(self):
        _, run = self.refresh([(True,), None])
        self.assertIn('--recent-scores', run.call_args.args[0])
        self.assertEqual(run.call_args.kwargs['timeout'], 240)

    def test_failed_import_does_not_roll_back_cooldown(self):
        connection, run = self.refresh(
            [(True,), (False,)], subprocess.TimeoutExpired('importer', 240))
        run.assert_called_once()
        self.assertEqual(connection.__exit__.call_args.args, (None, None, None))


if __name__ == '__main__':
    unittest.main()
