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


class DailyPregameTests(unittest.TestCase):
    def test_cli_initializes_archive_and_removes_batch_limit_for_one_day(self):
        connection = MagicMock()
        with patch.object(pregame_worker, 'get_db_connection', return_value=connection), \
             patch('utility.model_evaluation.install_archive') as install, \
             patch.object(pregame_worker, 'collect', return_value={'archived': 30}) as collect:
            result = pregame_worker.main(['--date', '2026-11-08', '--all-games', '--strict'])
        install.assert_called_once_with(connection)
        collect.assert_called_once_with(start_date=date(2026, 11, 8), end_date=date(2026, 11, 8),
                                        batch_size=None, strict=True)
        self.assertEqual(result['archived'], 30)

    def test_strict_lock_conflict_is_not_reported_as_success(self):
        connection = MagicMock()
        connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (False,)
        with patch.object(pregame_worker, 'get_db_connection', return_value=connection):
            with self.assertRaisesRegex(RuntimeError, 'Another pregame archive batch'):
                pregame_worker.collect(strict=True)

    def run_day(self, count, batch_size=None, save=True, scheduled='2099-11-08T20:00:00Z', strict=True):
        from contextlib import ExitStack
        import pandas as pd
        day = date(2099, 11, 8)
        games = [dict(gameid=str(i), date=day, season='2099-00', away_team=f'A{i}', home_team=f'B{i}')
                 for i in range(count)]
        connection = MagicMock()
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.side_effect = [games, [], [], [], []]
        cursor.fetchone.return_value = (save,)
        def attach(rows, *args, **kwargs):
            for row in rows:
                row['espn_scheduled_at'] = scheduled
        with ExitStack() as stack:
            stack.enter_context(patch.object(pregame_worker, 'get_db_connection', return_value=connection))
            stack.enter_context(patch('utility.game_broadcasts.attach_broadcasts', side_effect=attach))
            for name in ('load_history', 'load_net_rankings', 'load_pregame_kenpom'):
                stack.enter_context(patch('modeling.data.' + name, return_value=pd.DataFrame()))
            stack.enter_context(patch('modeling.data.game_location', return_value='away'))
            stack.enter_context(patch('modeling.game_prediction.get_or_create_prediction', return_value={'model_version': 'test'}))
            archive = stack.enter_context(patch('utility.model_evaluation.archive_pregame'))
            result = pregame_worker._collect(start_date=day, end_date=day, batch_size=batch_size, strict=strict)
        queries = [call.args for call in cursor.execute.call_args_list]
        broadcasts = next(args for args in queries if 'SELECT * FROM display_broadcasts' in args[0])
        archives = next(args for args in queries if 'SELECT game_date,pair_key' in args[0])
        self.assertNotIn('captured_at', broadcasts[0])
        self.assertIn('captured_at < scheduled_at', archives[0])
        self.assertEqual(broadcasts[1], (day, day))
        return result, archive.call_count

    def test_daily_mode_archives_more_than_25_games(self):
        summary, calls = self.run_day(31)
        self.assertEqual(calls, 31)
        self.assertEqual(summary['archived'], 31)
        self.assertEqual(summary['failed'], 0)

    def test_background_batch_limit_is_preserved(self):
        summary, calls = self.run_day(31, batch_size=25, strict=False)
        self.assertEqual(calls, 25)
        self.assertEqual(summary['deferred'], 6)

    def test_unsaved_forecasts_fail_daily_coverage(self):
        with self.assertRaisesRegex(RuntimeError, 'Incomplete verified pregame coverage'):
            self.run_day(1, save=False)

    def test_missing_tipoff_is_reported_as_missed(self):
        with patch.object(pregame_worker, 'deadline', return_value=pregame_worker.datetime(2020, 1, 1, tzinfo=timezone.utc)):
            with self.assertRaisesRegex(RuntimeError, '"missed_deadline": 1'):
                self.run_day(1, scheduled=None)

    def test_no_games_is_successful(self):
        summary, calls = self.run_day(0)
        self.assertEqual(summary['scheduled'], 0)
        self.assertEqual(calls, 0)
