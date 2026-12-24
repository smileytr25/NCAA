"""Keeps the Analytics booklet current: every finished game gets its report automatically.

A game's report is its Analytics page (utility.analytics.archive), built from the game's own data: no AI is
involved. While the API runs, this worker builds pages for every completed game of the current season that does
not have one yet, two minutes after start and then every BOOKLET_BUILD_MINUTES (30). Builds are resumable and
skip games that already have a page, so a run after a quiet stretch is fast. A file lock keeps two processes from
building at once. The last run's result is written next to the booklet exports for the booklet page to show.

Turn it off with BOOKLET_AUTO_BUILD=0; build by hand with:
    venv/bin/python -m utility.analytics.archive build --season 2026-27
"""
from datetime import datetime, timezone
import fcntl
import json
import logging
import os
from pathlib import Path
import threading

LOGGER = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
LOCK_PATH = ROOT / '.local' / 'locks' / 'booklet-build.lock'
STATUS_DIR = ROOT / '.local' / 'booklets'
FIRST_RUN_SECONDS = 120

_thread = None
_stop = threading.Event()


def enabled():
    return os.getenv('BOOKLET_AUTO_BUILD', '1').lower() not in {'0', 'false', 'no', 'off'}


def interval_seconds():
    try:
        return max(5, int(os.getenv('BOOKLET_BUILD_MINUTES', '30'))) * 60
    except ValueError:
        return 30 * 60


def status_path(season):
    return STATUS_DIR / f'auto-build-{season}.json'


def read_status(season):
    """The last automatic run for a season, or None."""
    try:
        return json.loads(status_path(season).read_text())
    except (OSError, ValueError):
        return None


def updater_status(season, active_season, now=None):
    last_run = read_status(season)
    interval = interval_seconds()
    state = 'waiting'
    if not enabled():
        state = 'disabled'
    elif season != active_season:
        state = 'archived'
    else:
        try:
            with LOCK_PATH.open('r') as lock:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            state = 'running'
        except OSError:
            pass
        if state != 'running' and last_run:
            try:
                finished = datetime.fromisoformat(last_run['finished_at'])
                age = ((now or datetime.now(timezone.utc)) - finished).total_seconds()
                state = 'stale' if age > interval * 2 else 'current'
            except (TypeError, ValueError, KeyError):
                state = 'waiting'
    return dict(enabled=enabled(), every_minutes=interval // 60, last_run=last_run, state=state)


def run_once(season=None, build=None):
    """Build any missing pages for the season. Returns the result, or None when another process holds the lock."""
    from utility.util import arizona_today, get_season
    season = season or get_season(arizona_today())
    if build is None:
        from utility.analytics.archive import build
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK_PATH, 'w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return None
        started = datetime.now(timezone.utc)
        try:
            result = build(season, log=LOGGER.info)
            status = dict(result, season=season, ok=True)
        except Exception as error:  # noqa: BLE001 - one failed run must not stop the worker
            LOGGER.exception('Automatic booklet build failed for %s', season)
            status = dict(season=season, ok=False, error=str(error)[:300])
        status.update(started_at=started.isoformat(timespec='seconds'),
                      finished_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                      every_minutes=interval_seconds() // 60)
        try:
            STATUS_DIR.mkdir(parents=True, exist_ok=True)
            status_path(season).write_text(json.dumps(status))
        except OSError:
            LOGGER.exception('Could not record the booklet build status')
        return status


def _run():
    if _stop.wait(FIRST_RUN_SECONDS):
        return
    while not _stop.is_set():
        try:
            run_once()
        except Exception:  # noqa: BLE001
            LOGGER.exception('Booklet worker run failed')
        if _stop.wait(interval_seconds()):
            return


def start():
    global _thread
    if not enabled():
        return
    if _thread is None or not _thread.is_alive():
        _thread = threading.Thread(target=_run, name='booklet-builder', daemon=True)
        _thread.start()


def stop():
    _stop.set()
