"""Keep a running API process aligned with its tracked Git branch."""
import atexit
import logging
import os
from pathlib import Path
import shlex
import subprocess
import sys
import threading

LOGGER = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INTERVAL = 300
DEFAULT_STARTUP_DELAY = 10
COMMAND_TIMEOUT = 60
_thread = None
_stop = threading.Event()


def _run_git(*args):
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT,
    )


def _clean_worktree():
    return not _run_git("status", "--porcelain", "--untracked-files=normal").stdout.strip()


def sync_once(restart=None):
    """Fetch and fast-forward the tracked branch when it is strictly behind.

    Local edits, detached HEADs, divergent branches, and Git/network failures
    are all left untouched. Returns ``True`` only after a pull completed.
    """
    try:
        if not _clean_worktree():
            LOGGER.warning("Repository sync skipped: working tree is not clean")
            return False

        upstream = _run_git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}").stdout.strip()
        if not upstream:
            LOGGER.info("Repository sync skipped: current branch has no upstream")
            return False

        _run_git("fetch", "--quiet", "--prune")
        ahead, behind = (int(value) for value in _run_git(
            "rev-list", "--left-right", "--count", f"HEAD...{upstream}"
        ).stdout.split())
        if ahead or not behind:
            if ahead and behind:
                LOGGER.warning("Repository sync skipped: branch diverged from %s", upstream)
            return False

        _run_git("pull", "--ff-only", "--quiet")
        LOGGER.warning("Repository updated from %s; restarting API", upstream)
        (restart or restart_process)()
        return True
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        LOGGER.warning("Repository sync failed; API will continue unchanged: %s", error)
        return False


def restart_process():
    command = os.getenv("NCAA_API_RESTART_COMMAND")
    if command:
        argv = shlex.split(command)
        if not argv:
            raise ValueError("NCAA_API_RESTART_COMMAND is empty")
    else:
        argv = [sys.executable, *sys.argv]
    os.execvpe(argv[0], argv, os.environ.copy())


def _interval(name, default):
    try:
        return max(1, int(os.getenv(name, str(default))))
    except ValueError:
        return default


def _run():
    if _stop.wait(_interval("NCAA_REPO_SYNC_STARTUP_DELAY", DEFAULT_STARTUP_DELAY)):
        return
    while not _stop.is_set():
        sync_once()
        _stop.wait(_interval("NCAA_REPO_SYNC_INTERVAL", DEFAULT_INTERVAL))


def start():
    global _thread
    enabled = os.getenv("NCAA_REPO_SYNC_ENABLED", "1").lower() not in {"0", "false", "no", "off"}
    if not enabled or (_thread is not None and _thread.is_alive()):
        return
    _thread = threading.Thread(target=_run, name="repository-sync", daemon=True)
    _thread.start()


def _after_fork():
    global _thread, _stop
    _thread = None
    _stop = threading.Event()
    start()


atexit.register(_stop.set)
if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_after_fork)
