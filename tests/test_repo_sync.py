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
