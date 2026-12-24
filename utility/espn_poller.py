"""API-owned ESPN polling, coordinated across processes through Postgres."""
import atexit
import logging
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone, timedelta

from utility.db import get_db_connection

LOGGER = logging.getLogger(__name__)
INTERVAL = 120
RUN_TIMEOUT = 105
STARTUP_GRACE = 30
LOCK_ID = 726430112
_thread = None
_stop = threading.Event()
_schema_ready = False


def _ensure_schema(connection):
    global _schema_ready
    if _schema_ready:
        return
    # Commit DDL before the refresh lock: an ALTER left open during the import
    # would block the status endpoint from reading the countdown state.
    with connection:
        with connection.cursor() as cursor:
            cursor.execute("""CREATE TABLE IF NOT EXISTS espn_poll_state (
                id integer PRIMARY KEY CHECK (id = 1), last_attempt_at timestamptz NOT NULL
            )""")
            cursor.execute('ALTER TABLE espn_poll_state ADD COLUMN IF NOT EXISTS last_completed_at timestamptz')
            cursor.execute('ALTER TABLE espn_poll_state ADD COLUMN IF NOT EXISTS succeeded boolean')
            cursor.execute('ALTER TABLE espn_poll_state ADD COLUMN IF NOT EXISTS last_success_at timestamptz')
            cursor.execute('''UPDATE espn_poll_state SET last_success_at=last_completed_at
                WHERE succeeded IS TRUE AND last_success_at IS NULL''')
    _schema_ready = True


def refresh_if_due():
    started = time.monotonic()
    # Transaction locks work with transaction-pooling database URLs too.
    connection = get_db_connection()
    try:
        _ensure_schema(connection)
        with connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_try_advisory_xact_lock(%s)", (LOCK_ID,))
                if not cursor.fetchone()[0]:
                    return 5
                # The runtime database is SQLite, while production imports may
                # still use PostgreSQL. Keep the cooldown calculation portable;
                # SQLite does not support PostgreSQL's interval expressions.
                if connection.__class__.__module__ == 'utility.sqlite_compat':
                    cursor.execute("""SELECT (julianday(last_attempt_at) + %s / 86400.0
                        - julianday(clock_timestamp())) * 86400.0
                        FROM espn_poll_state WHERE id = 1""", (INTERVAL,))
                else:
                    cursor.execute("""SELECT EXTRACT(EPOCH FROM last_attempt_at + %s * interval '1 second' - clock_timestamp())
                        FROM espn_poll_state WHERE id = 1""", (INTERVAL,))
                row = cursor.fetchone()
                if row and row[0] is not None and float(row[0]) > 0:
                    return float(row[0])
                cursor.execute("""INSERT INTO espn_poll_state (id,last_attempt_at) VALUES (1, clock_timestamp())
                    ON CONFLICT (id) DO UPDATE SET last_attempt_at = EXCLUDED.last_attempt_at""")
                if connection.__class__.__module__ == 'utility.sqlite_compat':
                    # Commit the write before the child importer writes to this
                    # same database. Retain the process coordination file lock.
                    held_locks, connection.locks = connection.locks, []
                    try:
                        connection.commit()
                    finally:
                        connection.locks = held_locks
                LOGGER.warning("Starting ESPN score refresh")
                succeeded = False
                try:
                    subprocess.run(
                        [sys.executable, '-u', '-m', 'scraper.game_broadcasts_scraper', '--recent-scores'],
                        cwd=Path(__file__).resolve().parents[1],
                        check=True, timeout=RUN_TIMEOUT,
                    )
                except (subprocess.SubprocessError, OSError):
                    # Commit the attempt even on failure so other workers do not
                    # immediately hammer ESPN with retries.
                    LOGGER.exception("ESPN refresh failed; retrying on the next interval")
                else:
                    succeeded = True
                    LOGGER.warning("ESPN score refresh completed")
                cursor.execute('''UPDATE espn_poll_state SET last_completed_at=clock_timestamp(), succeeded=%s,
                    last_success_at=CASE WHEN %s THEN clock_timestamp() ELSE last_success_at END WHERE id=1''',
                               (succeeded, succeeded))
        return max(0, INTERVAL - (time.monotonic() - started))
    finally:
        connection.close()


def _run():
    # Let Flask finish startup and serve the first page before the initial
    # network/database refresh begins.  A refresh is still attempted promptly,
    # but it must never be the reason the site appears to hang on first load.
    _stop.wait(STARTUP_GRACE)
    while not _stop.is_set():
        try:
            delay = refresh_if_due()
        except Exception:
            LOGGER.exception("ESPN poller database check failed")
            delay = INTERVAL
        _stop.wait(delay)


def polling_status():
    """Expose database-coordinated timing, never a browser-created schedule."""
    connection = get_db_connection()
    try:
        with connection:
            with connection.cursor() as cursor:
                cursor.execute('SELECT pg_try_advisory_xact_lock(%s)', (LOCK_ID,))
                updating = not cursor.fetchone()[0]
                cursor.execute("SELECT to_regclass('espn_poll_state')")
                row = None
                if cursor.fetchone()[0]:
                    success_column = "(to_jsonb(s)->>'last_success_at')::timestamptz"
                    if connection.__class__.__module__ == 'utility.sqlite_compat':
                        cursor.execute("PRAGMA table_info(espn_poll_state)")
                        columns = {column[1] for column in cursor.fetchall()}
                        success_column = "last_success_at" if 'last_success_at' in columns else "NULL"
                    cursor.execute(f"""SELECT last_attempt_at,
                        (to_jsonb(s)->>'last_completed_at')::timestamptz,
                        (to_jsonb(s)->>'succeeded')::boolean, {success_column}
                        FROM espn_poll_state s WHERE id=1""")
                    row = cursor.fetchone()
                last_success = (row[3] or (row[1] if row[2] else None)) if row else None
                now = datetime.now(timezone.utc)
                return dict(enabled=True, updating=updating,
                            interval_seconds=INTERVAL, server_time=now.isoformat(),
                            last_attempt_at=row[0].isoformat() if row else None,
                            last_completed_at=row[1].isoformat() if row and row[1] else None,
                            succeeded=row[2] if row else None,
                            last_success_at=last_success.isoformat() if last_success else None,
                            next_update_at=(row[0] + timedelta(seconds=INTERVAL)).isoformat() if row else None)
    finally:
        connection.close()


def start():
    global _thread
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
