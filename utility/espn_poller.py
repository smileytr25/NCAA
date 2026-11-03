"""API-owned ESPN polling, coordinated across processes through Postgres."""
import atexit
import logging
import os
from pathlib import Path
import subprocess
import sys
import threading

from utility.db import get_db_connection

LOGGER = logging.getLogger(__name__)
INTERVAL = 300
LOCK_ID = 726430112
_thread = None
_stop = threading.Event()


def refresh_if_due():
    # Transaction locks work with transaction-pooling database URLs too.
    connection = get_db_connection()
    try:
        with connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_try_advisory_xact_lock(%s)", (LOCK_ID,))
                if not cursor.fetchone()[0]:
                    return
                cursor.execute("""CREATE TABLE IF NOT EXISTS espn_poll_state (
                    id integer PRIMARY KEY CHECK (id = 1),
                    last_attempt_at timestamptz NOT NULL
                )""")
                cursor.execute("""SELECT last_attempt_at > clock_timestamp() - interval '5 minutes'
                    FROM espn_poll_state WHERE id = 1""")
                row = cursor.fetchone()
                if row and row[0]:
                    return
                cursor.execute("""INSERT INTO espn_poll_state VALUES (1, clock_timestamp())
                    ON CONFLICT (id) DO UPDATE SET last_attempt_at = EXCLUDED.last_attempt_at""")
                LOGGER.warning("Starting ESPN score refresh")
                try:
                    subprocess.run(
                        [sys.executable, '-u', '-m', 'scraper.game_broadcasts_scraper', '--recent-scores'],
                        cwd=Path(__file__).resolve().parents[1],
                        check=True, timeout=240,
                    )
                except (subprocess.SubprocessError, OSError):
                    # Commit the attempt even on failure so other workers do not
                    # immediately hammer ESPN with retries.
                    LOGGER.exception("ESPN refresh failed; retrying on the next interval")
                else:
                    LOGGER.warning("ESPN score refresh completed")
    finally:
        connection.close()


def _run():
    while not _stop.is_set():
        try:
            refresh_if_due()
        except Exception:
            LOGGER.exception("ESPN poller database check failed")
        _stop.wait(INTERVAL)


def start():
    global _thread
    if os.getenv('ESPN_POLLING_ENABLED', '1').lower() in {'0', 'false', 'no'}:
        return
    if _thread is not None and _thread.is_alive():
        return
    _thread = threading.Thread(target=_run, name='espn-poller', daemon=True)
    _thread.start()


def _after_fork():
    global _thread, _stop
    _thread = None
    _stop = threading.Event()
    start()


atexit.register(_stop.set)
if hasattr(os, 'register_at_fork'):
    os.register_at_fork(after_in_child=_after_fork)
