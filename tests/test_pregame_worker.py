from datetime import date, timezone
import unittest
from unittest.mock import MagicMock, patch
from utility import pregame_worker
from utility.model_evaluation import archive_pregame


class PregameWorkerTests(unittest.TestCase):
    def test_missing_tipoff_uses_arizona_midnight(self):
        cutoff = pregame_worker.deadline({'date': date(2026, 11, 4)})
        self.assertEqual(cutoff.astimezone(timezone.utc).isoformat(), '2026-11-04T07:00:00+00:00')

    def test_explicit_tipoff_preserved(self):
        cutoff = pregame_worker.deadline({'date': date(2026, 11, 4), 'espn_scheduled_at': '2026-11-05T02:00:00Z'})
        self.assertEqual(cutoff.hour, 2)

    def test_other_worker_prevents_duplicate_batch(self):
        connection = MagicMock()
        connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (False,)
        with patch.object(pregame_worker, 'get_db_connection', return_value=connection), patch.object(pregame_worker, '_collect') as collect:
            pregame_worker.collect()
        collect.assert_not_called()
        connection.close.assert_called_once()

    def test_lock_holder_processes_batch(self):
        connection = MagicMock()
        connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (True,)
        with patch.object(pregame_worker, 'get_db_connection', return_value=connection), patch.object(pregame_worker, '_collect') as collect:
            pregame_worker.collect()
        collect.assert_called_once()

    def test_elapsed_cutoff_and_live_scores_cannot_be_archived(self):
        for game in [dict(espn_scheduled_at='2020-01-01T07:00:00Z'), dict(espn_scheduled_at='2099-01-01T07:00:00Z', away_points=2)]:
            connection = MagicMock()
            archive_pregame(connection, game, {})
            connection.cursor.assert_not_called()
