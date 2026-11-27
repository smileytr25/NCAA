"""Keep a running API process aligned with its tracked Git branch.

Friends' installs of the packaged app have no Git checkout; for them the same checks and updates go through GitHub's
API instead (utility.install_source), against the same branch.

A background thread fetches the upstream branch on an interval. When the
"auto update" preference is on (the default), it fast-forwards and restarts
the API; otherwise it only records that updates are waiting so Settings can
offer them. Pulls that only touch the committed SQLite snapshot do not need a
restart, because the API reloads the snapshot on its next request.
"""
import atexit
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
import shlex
import subprocess
import sys
import threading

LOGGER = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
SETTINGS_PATH = ROOT / ".local" / "app-settings.json"
DEFAULT_INTERVAL = 300
DEFAULT_STARTUP_DELAY = 10
COMMAND_TIMEOUT = 60
# Paths the running API picks up without a restart.
HOT_RELOAD_PREFIXES = ("data/sqlite/",)
_thread = None
_stop = threading.Event()
_sync_lock = threading.Lock()
_state_lock = threading.Lock()
_state = {"checked_at": None, "error": None, "updating": False, "last_update": None}


def _run_git(*args):
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT,
    )


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _set_state(**values):
    with _state_lock:
        _state.update(values)


def _dirty_files():
    output = _run_git("status", "--porcelain", "--untracked-files=normal").stdout
    return [line[3:] for line in output.splitlines() if line.strip()]


def env_enabled():
    return os.getenv("NCAA_REPO_SYNC_ENABLED", "1").lower() not in {"0", "false", "no", "off"}


def load_settings():
    try:
        data = json.loads(SETTINGS_PATH.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def auto_update_enabled():
    return env_enabled() and bool(load_settings().get("auto_update", True))


def save_settings(settings):
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = SETTINGS_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(settings, indent=2) + "\n")
    temporary.replace(SETTINGS_PATH)


def set_auto_update(enabled):
    settings = load_settings()
    settings["auto_update"] = bool(enabled)
    save_settings(settings)
    return auto_update_enabled()


def needs_restart(changed_files):
    """Restart unless every changed path is one the API reloads by itself."""
    if not changed_files:
        return True
    return not all(path.startswith(HOT_RELOAD_PREFIXES) for path in changed_files)


def _pending_commits(upstream, limit=30):
    output = _run_git(
        "log", f"--max-count={limit}", "--format=%H%x1f%h%x1f%s%x1f%an%x1f%cI", f"HEAD..{upstream}"
    ).stdout
    commits = []
    for line in output.splitlines():
        parts = line.split("\x1f")
        if len(parts) == 5:
            sha, short, subject, author, committed = parts
            commits.append({"sha": sha, "short": short, "subject": subject, "author": author, "date": committed})
    return commits


def _archive_status(result):
    from utility import install_source
    try:
        archive = install_source.status()
        _set_state(checked_at=_now(), error=None)
        changed = archive.pop("changed")
        result.update(archive, checked_at=_state["checked_at"], error=None,
                      code_update=bool(archive["behind"]) and (changed is None or needs_restart(changed)))
    except Exception as error:          # network, GitHub, or a revoked token: the app keeps running as it is
        message = _archive_error(error)
        _set_state(error=message)
        result["error"] = message
    return result


def _archive_error(error):
    """A friend-readable reason an update check failed."""
    code = getattr(getattr(error, "response", None), "status_code", None)
    if code in (401, 403, 404):
        return "Courtside's update access was turned off or has expired. Ask for a new installer to keep getting updates."
    if code is None and "Connection" in type(error).__name__:
        return "Couldn't reach GitHub to check for updates. Courtside will try again shortly."
    return f"Checking for updates failed ({error})."


def _archive_sync(restart):
    from utility import install_source
    try:
        archive = install_source.status()
    except Exception as error:
        raise RuntimeError(_archive_error(error)) from error
    _set_state(checked_at=_now(), error=None)
    if not archive["behind"]:
        return False
    _set_state(updating=True)
    before, after, changed = install_source.apply(archive["latest"])
    _set_state(updating=False, last_update={"at": _now(), "from": before, "commits": archive["behind"]})
    if needs_restart(changed):
        LOGGER.warning("Install updated to %s; restarting API", after[:7])
        (restart or restart_process)()
    else:
        LOGGER.warning("Install data updated to %s; no restart needed", after[:7])
    return True


def status(fetch=False):
    """Describe how the local checkout compares with its upstream branch."""
    with _state_lock:
        result = dict(_state)
    result.update({"auto_update": auto_update_enabled(), "sync_enabled": env_enabled()})
    from utility import install_source
    if install_source.is_archive():
        return _archive_status(result)
    try:
        if fetch:
            with _sync_lock:
                _run_git("fetch", "--quiet", "--prune")
            _set_state(checked_at=_now(), error=None)
            result.update(checked_at=_state["checked_at"], error=None)
        head = _run_git("rev-parse", "HEAD").stdout.strip()
        branch = _run_git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        result.update(head=head, branch=branch, dirty_files=_dirty_files()[:20])
        try:
            upstream = _run_git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}").stdout.strip()
        except subprocess.CalledProcessError:
            upstream = ""
        if not upstream:
            result.update(upstream=None, ahead=0, behind=0, commits=[], code_update=False,
                          blocked="This branch doesn't track a remote branch.")
            return result
        ahead, behind = (int(value) for value in _run_git(
            "rev-list", "--left-right", "--count", f"HEAD...{upstream}"
        ).stdout.split())
        changed = _run_git("diff", "--name-only", f"HEAD...{upstream}").stdout.split() if behind else []
        blocked = None
        if result["dirty_files"]:
            blocked = "Local changes in the project folder. Commit or discard them to update."
        elif ahead and behind:
            blocked = f"This copy has {ahead} commit{'s' if ahead != 1 else ''} that aren't on {upstream}."
        result.update(
            upstream=upstream,
            ahead=ahead,
            behind=behind,
            commits=_pending_commits(upstream) if behind else [],
            code_update=bool(behind) and needs_restart(changed),
            blocked=blocked,
        )
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        message = getattr(error, "stderr", None) or str(error)
        _set_state(error=message.strip())
        result["error"] = message.strip()
    return result


def sync_once(restart=None, fetch=True, wait=False):
    """Fetch and fast-forward the tracked branch when it is strictly behind.

    Local edits, detached HEADs, divergent branches, and Git/network failures
    are all left untouched. Returns ``True`` only after a pull completed.
    """
    acquired = _sync_lock.acquire(timeout=COMMAND_TIMEOUT * 2) if wait else _sync_lock.acquire(blocking=False)
    if not acquired:
        LOGGER.info("Repository sync skipped: another sync is running")
        return False
    try:
        from utility import install_source
        if install_source.is_archive():
            return _archive_sync(restart)
        if _dirty_files():
            LOGGER.warning("Repository sync skipped: working tree is not clean")
            return False

        upstream = _run_git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}").stdout.strip()
        if not upstream:
            LOGGER.info("Repository sync skipped: current branch has no upstream")
            return False

        if fetch:
            _run_git("fetch", "--quiet", "--prune")
            _set_state(checked_at=_now(), error=None)
        ahead, behind = (int(value) for value in _run_git(
            "rev-list", "--left-right", "--count", f"HEAD...{upstream}"
        ).stdout.split())
        if ahead or not behind:
            if ahead and behind:
                LOGGER.warning("Repository sync skipped: branch diverged from %s", upstream)
            return False

        before = _run_git("rev-parse", "HEAD").stdout.strip()
        _set_state(updating=True)
        _run_git("pull", "--ff-only", "--quiet")
        changed = _run_git("diff", "--name-only", f"{before}..HEAD").stdout.split()
        _set_state(updating=False, last_update={"at": _now(), "from": before, "commits": behind})
        if needs_restart(changed):
            LOGGER.warning("Repository updated from %s; restarting API", upstream)
            (restart or restart_process)()
        else:
            LOGGER.warning("Repository data updated from %s; no restart needed", upstream)
        return True
    except Exception as error:          # Git, network, GitHub: the API keeps running unchanged
        message = (getattr(error, "stderr", None) or str(error)).strip()
        _set_state(updating=False, error=message)
        LOGGER.warning("Repository sync failed; API will continue unchanged: %s", message)
        return False
    finally:
        _sync_lock.release()


def update_in_background():
    """Start a pull now, whatever the auto-update preference. Returns False if one is running."""
    if _sync_lock.locked():
        return False
    _set_state(updating=True, error=None)
    def run():
        try:
            sync_once(wait=True)
        finally:
            _set_state(updating=False)
    threading.Thread(target=run, name="repository-update", daemon=True).start()
    return True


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


def sync_data():
    """Bring data/sqlite up to the published snapshot (utility.data_branch), fetching only changed parts.

    The snapshot lives off the code branch, so data arrives on its own schedule, whatever the code is doing; the API
    reloads it on its next request. Returns the changed file names, [] when current, or None when unavailable.
    """
    try:
        from utility import install_source
        if install_source.is_archive():
            changed = install_source.sync_data()
        else:
            from utility import data_branch
            changed = data_branch.sync()
        if changed:
            LOGGER.warning("Data snapshot updated (%d files)", len(changed))
        return changed
    except Exception as error:          # offline, or the branch isn't published yet: keep the current data
        LOGGER.warning("Data sync failed; keeping the current snapshot: %s", error)
        return None


def _run():
    if _stop.wait(_interval("NCAA_REPO_SYNC_STARTUP_DELAY", DEFAULT_STARTUP_DELAY)):
        return
    while not _stop.is_set():
        sync_data()
        if auto_update_enabled():
            sync_once()
        else:
            # Still fetch, so Settings can say updates are waiting.
            status(fetch=True)
        _stop.wait(_interval("NCAA_REPO_SYNC_INTERVAL", DEFAULT_INTERVAL))


def start():
    global _thread
    if not env_enabled() or (_thread is not None and _thread.is_alive()):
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
