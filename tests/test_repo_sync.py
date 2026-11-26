import subprocess
import unittest
from unittest.mock import patch

from utility import repo_sync


def git_result(stdout=""):
    return subprocess.CompletedProcess(["git"], 0, stdout=stdout, stderr="")


class RepoSyncTests(unittest.TestCase):
    def test_sync_pulls_only_when_clean_and_strictly_behind(self):
        calls = []

        def run(*args):
            calls.append(args)
            if args[0] == "status":
                return git_result()
            if args[0] == "rev-parse":
                return git_result("origin/main\n")
            if args[0] == "rev-list":
                return git_result("0 2\n")
            return git_result()

        with patch.object(repo_sync, "_run_git", side_effect=run), patch.object(repo_sync, "restart_process") as restart:
            self.assertTrue(repo_sync.sync_once())

        self.assertTrue(any(call[0:2] == ("pull", "--ff-only") for call in calls))
        restart.assert_called_once_with()


    def test_sync_leaves_dirty_worktree_alone(self):
        with patch.object(repo_sync, "_run_git", return_value=git_result(" M api.py\n")) as run, \
                patch.object(repo_sync, "restart_process") as restart:
            self.assertFalse(repo_sync.sync_once())
        run.assert_called_once()
        restart.assert_not_called()


class RepoSyncRestartTests(unittest.TestCase):
    def test_snapshot_only_pulls_skip_restart(self):
        self.assertFalse(repo_sync.needs_restart(["data/sqlite/manifest.json", "data/sqlite/database.part001.gz"]))
        self.assertTrue(repo_sync.needs_restart(["data/sqlite/manifest.json", "api.py"]))
        self.assertTrue(repo_sync.needs_restart([]))

    def test_data_only_pull_does_not_restart(self):
        def run(*args):
            if args[0] == "rev-parse":
                return git_result("origin/main\n")
            if args[0] == "rev-list":
                return git_result("0 1\n")
            if args[0] == "diff":
                return git_result("data/sqlite/manifest.json\n")
            return git_result()

        with patch.object(repo_sync, "_run_git", side_effect=run), patch.object(repo_sync, "restart_process") as restart:
            self.assertTrue(repo_sync.sync_once())
        restart.assert_not_called()

    def test_auto_update_preference_round_trips(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(repo_sync, "SETTINGS_PATH", Path(folder) / "app-settings.json"):
            self.assertTrue(repo_sync.auto_update_enabled())
            self.assertFalse(repo_sync.set_auto_update(False))
            self.assertFalse(repo_sync.auto_update_enabled())
