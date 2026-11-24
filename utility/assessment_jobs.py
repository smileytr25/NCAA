"""Durable, single-worker background jobs for local postgame assessments.

Jobs live in the attached personal SQLite database (``game_assessment_jobs``)
so they survive API restarts and data-snapshot refreshes and are never
published. HTTP handlers only enqueue and read jobs; one worker thread per
machine (guarded by a process-wide file lock) claims queued jobs with a
conditional UPDATE, builds and freezes the evidence packet, asks Claude for the
report (``utility.claude_provider``) and stores the validated result with its
token usage and cost. A monthly budget guard stops new jobs once recorded spend
reaches ``PIVOT_MONTHLY_BUDGET_USD``.

Run a foreground worker instead of the API thread with:
    venv/bin/python -m utility.assessment_jobs worker
"""
import argparse
import atexit
from contextlib import closing
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
import sqlite3
import threading
import time
import uuid

from utility.claude_provider import DEEP_MODEL, STANDARD_MODEL, BudgetExceeded, generate_report
from utility.game_assessment import (CONTEXT_VERSION, PROMPT_VERSION, AssessmentError, ContextUnavailable,
                                     clean_question, context_digest)

LOGGER = logging.getLogger(__name__)
# The jobs table lives in the private personal database (never in the published snapshot),
# so a fresh checkout creates it here on first use.
SCHEMA = '''
CREATE TABLE IF NOT EXISTS game_assessment_jobs (
    job_id TEXT PRIMARY KEY,
    dedupe_key TEXT NOT NULL,
    game_key TEXT NOT NULL,
    gameid TEXT NOT NULL,
    season TEXT NOT NULL,
    game_date DATE NOT NULL,
    away_team TEXT NOT NULL,
    home_team TEXT NOT NULL,
    question TEXT,
    model_name TEXT NOT NULL,
    context_version TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'complete', 'failed', 'cancelled')),
    stage TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    worker_id TEXT,
    heartbeat_at TIMESTAMPTZ,
    context_json JSONB,
    context_sha256 TEXT,
    assessment_json JSONB,
    error_code TEXT,
    error TEXT,
    retryable BOOLEAN,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    mode TEXT NOT NULL DEFAULT 'standard',
    usage_json JSONB,
    cost_usd DOUBLE PRECISION
);
-- At most one queued/running job per game + question + model + contract.
CREATE UNIQUE INDEX IF NOT EXISTS idx_game_assessment_jobs_active
    ON game_assessment_jobs (dedupe_key) WHERE status IN ('queued', 'running');
CREATE INDEX IF NOT EXISTS idx_game_assessment_jobs_queue ON game_assessment_jobs (status, created_at);
CREATE INDEX IF NOT EXISTS idx_game_assessment_jobs_game ON game_assessment_jobs (game_key, created_at);
'''
ACTIVE = ('queued', 'running')
TERMINAL = ('complete', 'failed', 'cancelled')
STAGES = ('queued', 'building_context', 'generating', 'validating', 'complete', 'failed', 'cancelled')
# Columns added after the first release; ``install`` adds them to older personal databases.
ADDED_COLUMNS = (('mode', "TEXT NOT NULL DEFAULT 'standard'"), ('usage_json', 'JSONB'), ('cost_usd', 'DOUBLE PRECISION'))
BUDGET_USD = float(os.getenv('PIVOT_MONTHLY_BUDGET_USD', '90'))
MAX_ACTIVE = int(os.getenv('GAME_ASSESSMENT_MAX_QUEUE', '6'))
TIMEOUT = int(os.getenv('GAME_ASSESSMENT_TIMEOUT', '360'))
MAX_ATTEMPTS = 2
POLL_SECONDS = 5

_wake = threading.Event()
_stop = threading.Event()
_thread = None


class QueueFull(Exception):
    pass


def _now():
    return datetime.now(timezone.utc)


def _integrity_errors():
    errors = (sqlite3.IntegrityError,)
    try:
        import psycopg2
        errors += (psycopg2.IntegrityError,)
    except ImportError:  # pragma: no cover
        pass
    return errors


def install(connection):
    with connection.cursor() as cursor:
        cursor.execute(SCHEMA)
        cursor.execute('SELECT * FROM game_assessment_jobs LIMIT 0')
        present = {column[0] for column in cursor.description}
        for name, definition in ADDED_COLUMNS:
            if name not in present:
                cursor.execute(f'ALTER TABLE game_assessment_jobs ADD COLUMN {name} {definition}')
    connection.commit()


# ------------------------------------------------------------------ spend

def _month_start(now=None):
    now = now or _now()
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _next_month(now=None):
    start = _month_start(now)
    return start.replace(year=start.year + (start.month == 12), month=start.month % 12 + 1)


def month_spend(connection, now=None):
    """This month's recorded Claude spend (UTC months), counting failed
    reports too, since their tokens were spent."""
    rows = _fetch(connection, '''SELECT model_name, mode, status, cost_usd, usage_json FROM game_assessment_jobs
        WHERE cost_usd IS NOT NULL AND updated_at >= %s''', (_month_start(now),))
    by_model = {}
    for row in rows:
        models = ((row.get('usage_json') or {}).get('models')) or [row['model_name']]
        entry = by_model.setdefault(models[-1], dict(model=models[-1], reports=0, failed=0, cost_usd=0.0))
        entry['reports' if row['status'] == 'complete' else 'failed'] += 1
        entry['cost_usd'] += float(row['cost_usd'] or 0)
    total = sum(entry['cost_usd'] for entry in by_model.values())
    reports = sum(entry['reports'] for entry in by_model.values())
    for entry in by_model.values():
        entry['cost_usd'] = round(entry['cost_usd'], 4)
        entry['average_usd'] = round(entry['cost_usd'] / entry['reports'], 5) if entry['reports'] else None
    return dict(month=_month_start(now).strftime('%Y-%m'), spent_usd=round(total, 4), budget_usd=BUDGET_USD,
                remaining_usd=round(max(0.0, BUDGET_USD - total), 4), blocked=total >= BUDGET_USD,
                resets_on=_next_month(now).date().isoformat(), reports=reports,
                average_usd=round(total / reports, 5) if reports else None,
                by_model=sorted(by_model.values(), key=lambda entry: -entry['cost_usd']))


def check_budget(connection, now=None):
    spend = month_spend(connection, now)
    if spend['blocked']:
        reset = _next_month(now)
        raise BudgetExceeded(f"This month's Claude spend (${spend['spent_usd']:.2f}) has reached the "
                             f"${BUDGET_USD:.2f} budget. New reports start again on {reset.strftime('%B')} {reset.day}. "
                             'Raise PIVOT_MONTHLY_BUDGET_USD in .env to allow more.', retryable=False)
    return spend


def dedupe_key(game_key, question, model):
    normalized = ' '.join((question or '').lower().split())
    material = json.dumps([game_key, normalized, model, CONTEXT_VERSION, PROMPT_VERSION])
    return hashlib.sha256(material.encode()).hexdigest()


def _fetch(connection, sql, params=(), one=False):
    from psycopg2.extras import RealDictCursor
    with connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(sql, params)
        if one:
            row = cursor.fetchone()
            return dict(row) if row else None
        return [dict(row) for row in cursor.fetchall()]


def _execute(connection, sql, params=()):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.rowcount


def get_job(connection, job_id):
    return _fetch(connection, 'SELECT * FROM game_assessment_jobs WHERE job_id=%s', (str(job_id),), one=True)


def latest_for_game(connection, gameid):
    return _fetch(connection, '''SELECT * FROM game_assessment_jobs WHERE gameid=%s
        ORDER BY created_at DESC, job_id DESC LIMIT 1''', (str(gameid),), one=True)


def active_count(connection):
    return _fetch(connection, "SELECT COUNT(*) AS count FROM game_assessment_jobs WHERE status IN ('queued','running')",
                  one=True)['count']


def create_or_reuse(connection, gameid, question=None, regenerate=False, model=None, resolve=None, deep=False):
    """Return ``(job, created)``. Repeated clicks reuse the active job.
    ``deep`` asks for a Sonnet deep dive with the full analytics store."""
    from utility.game_assessment_context import resolve_game
    model = model or (DEEP_MODEL if deep else STANDARD_MODEL)
    mode = 'deep' if deep else 'standard'
    question = clean_question(question)
    game = (resolve or resolve_game)(connection, gameid)
    key = dedupe_key(game['game_key'], question, model)
    active = _fetch(connection, '''SELECT * FROM game_assessment_jobs WHERE dedupe_key=%s
        AND status IN ('queued','running') LIMIT 1''', (key,), one=True)
    if active:
        return active, False
    if not regenerate:
        done = _fetch(connection, '''SELECT * FROM game_assessment_jobs WHERE dedupe_key=%s AND status='complete'
            ORDER BY completed_at DESC LIMIT 1''', (key,), one=True)
        if done:
            return done, False
    if active_count(connection) >= MAX_ACTIVE:
        raise QueueFull(f'{MAX_ACTIVE} assessments are already waiting. Try again when one finishes.')
    check_budget(connection)
    job_id, now = uuid.uuid4().hex, _now()
    try:
        _execute(connection, '''INSERT INTO game_assessment_jobs
            (job_id, dedupe_key, game_key, gameid, season, game_date, away_team, home_team, question, model_name,
             context_version, prompt_version, status, stage, attempts, created_at, updated_at, mode)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'queued','queued',0,%s,%s,%s)''',
                 (job_id, key, game['game_key'], str(game['gameid']), game['season'], game['date'], game['away_team'],
                  game['home_team'], question, model, CONTEXT_VERSION, PROMPT_VERSION, now, now, mode))
        connection.commit()
    except _integrity_errors():
        # Another request inserted the same active job first.
        connection.rollback()
        active = _fetch(connection, '''SELECT * FROM game_assessment_jobs WHERE dedupe_key=%s
            AND status IN ('queued','running') LIMIT 1''', (key,), one=True)
        if active:
            return active, False
        raise
    _wake.set()
    return get_job(connection, job_id), True


def cancel(connection, job_id):
    """Cancel a queued job. Running generations cannot be interrupted safely."""
    now = _now()
    changed = _execute(connection, '''UPDATE game_assessment_jobs SET status='cancelled', stage='cancelled',
        completed_at=%s, updated_at=%s WHERE job_id=%s AND status='queued' ''', (now, now, str(job_id)))
    connection.commit()
    return changed == 1


def claim_next(connection, worker_id):
    """Atomically move the oldest queued job to running for this worker."""
    for _ in range(5):
        candidate = _fetch(connection, '''SELECT job_id, context_json FROM game_assessment_jobs WHERE status='queued'
            ORDER BY created_at, job_id LIMIT 1''', one=True)
        if not candidate:
            connection.rollback()
            return None
        now = _now()
        stage = 'generating' if candidate.get('context_json') else 'building_context'
        claimed = _execute(connection, '''UPDATE game_assessment_jobs SET status='running', stage=%s, worker_id=%s,
            attempts=attempts+1, started_at=COALESCE(started_at, %s), heartbeat_at=%s, updated_at=%s,
            error=NULL, error_code=NULL, retryable=NULL
            WHERE job_id=%s AND status='queued' ''', (stage, worker_id, now, now, now, candidate['job_id']))
        if claimed == 1:
            connection.commit()
            return get_job(connection, candidate['job_id'])
        connection.rollback()  # Claimed or cancelled concurrently; try the next one.
    return None


def _owned_update(connection, job_id, worker_id, assignments, params):
    now = _now()
    changed = _execute(connection, f'''UPDATE game_assessment_jobs SET {assignments}, heartbeat_at=%s, updated_at=%s
        WHERE job_id=%s AND worker_id=%s AND status='running' ''', (*params, now, now, job_id, worker_id))
    connection.commit()
    return changed == 1


def set_stage(connection, job_id, worker_id, stage):
    return _owned_update(connection, job_id, worker_id, 'stage=%s', (stage,))


def freeze_context(connection, job_id, worker_id, context):
    return _owned_update(connection, job_id, worker_id, 'context_json=%s, context_sha256=%s, stage=%s',
                         (context, context_digest(context), 'generating'))


def finish(connection, job_id, worker_id, assessment):
    usage = (assessment or {}).get('usage')
    return _owned_update(connection, job_id, worker_id, "status='complete', stage='complete', assessment_json=%s, "
                         'completed_at=%s, usage_json=%s, cost_usd=%s',
                         (assessment, _now(), usage, (usage or {}).get('cost_usd')))


def fail(connection, job_id, worker_id, code, message, retryable=True, usage=None):
    """Failed reports keep their usage: tokens spent on rejected replies count
    toward the monthly budget."""
    return _owned_update(connection, job_id, worker_id,
                         "status='failed', stage='failed', error_code=%s, error=%s, retryable=%s, completed_at=%s, "
                         'usage_json=%s, cost_usd=%s',
                         (code, message[:500], bool(retryable), _now(), usage, (usage or {}).get('cost_usd')))


def recover_stale(connection, all_running=False, stale_after=timedelta(seconds=TIMEOUT * 2 + 120)):
    """Requeue running jobs whose worker died (e.g. the API restarted).

    Called with ``all_running=True`` only by the worker holding the machine-wide
    lock, which proves no other worker is processing them.
    """
    now = _now()
    rows = _fetch(connection, "SELECT job_id, attempts, heartbeat_at FROM game_assessment_jobs WHERE status='running'")
    recovered = []
    for row in rows:
        heartbeat = row.get('heartbeat_at')
        if not all_running and heartbeat and heartbeat > now - stale_after:
            continue
        if (row.get('attempts') or 0) < MAX_ATTEMPTS:
            _execute(connection, '''UPDATE game_assessment_jobs SET status='queued', stage='queued', worker_id=NULL,
                updated_at=%s WHERE job_id=%s AND status='running' ''', (now, row['job_id']))
        else:
            _execute(connection, '''UPDATE game_assessment_jobs SET status='failed', stage='failed',
                error_code='interrupted', retryable=TRUE, completed_at=%s, updated_at=%s,
                error='The assessment was interrupted twice (the API stopped while it was running). Retry to start again.'
                WHERE job_id=%s AND status='running' ''', (now, now, row['job_id']))
        recovered.append(row['job_id'])
    connection.commit()
    return recovered


def process(connection, job, worker_id, build_context=None, generate=generate_report):
    """Run one claimed job to a terminal state. Never raises."""
    from utility.game_assessment_context import load_assessment_context
    build_context = build_context or load_assessment_context
    job_id = job['job_id']
    try:
        context = job.get('context_json')
        if context is None:
            context = build_context(connection, job['gameid'], job.get('question'))
            if context['game']['game_key'] != job['game_key']:
                raise ContextUnavailable('The stored game changed since this job was created. Start a new assessment.')
            freeze_context(connection, job_id, worker_id, context)
            from utility.analytics.archive import save_from_context
            save_from_context(context)  # The booklet keeps every report's Analytics page.
        else:
            set_stage(connection, job_id, worker_id, 'generating')
        check_budget(connection)  # Spend may have reached the budget while this job waited.
        report = lambda stage: set_stage(connection, job_id, worker_id, stage)
        assessment = generate(context, model=job['model_name'], deep=job.get('mode') == 'deep', on_stage=report)
        finish(connection, job_id, worker_id, assessment)
    except AssessmentError as error:
        connection.rollback()
        fail(connection, job_id, worker_id, error.code, error.message, error.retryable, getattr(error, 'usage', None))
    except Exception:
        connection.rollback()
        LOGGER.exception('Assessment job %s failed unexpectedly', job_id)
        fail(connection, job_id, worker_id, 'internal_error',
             'An unexpected error stopped this assessment. Check the API log, then retry.')


def public_job(row):
    """Browser-safe job view: no prompt text, stack traces or raw packet."""
    if not row:
        return None
    context = row.get('context_json') or {}
    prediction = context.get('pregame_prediction') or {}
    game = context.get('game') or {}
    def stamp(value):
        return value.isoformat() if hasattr(value, 'isoformat') else value
    assessment = row.get('assessment_json') if row['status'] == 'complete' else None
    if assessment:
        assessment = {key: value for key, value in assessment.items() if key != 'usage'}
    usage = row.get('usage_json') or {}
    return dict(
        job_id=row['job_id'], status=row['status'], stage=row['stage'], terminal=row['status'] in TERMINAL,
        attempts=row.get('attempts'), model=row['model_name'], mode=row.get('mode') or 'standard',
        question=row.get('question'),
        cost=dict(usd=row.get('cost_usd'), input_tokens=usage.get('input_tokens'), output_tokens=usage.get('output_tokens'),
                  cache_read_input_tokens=usage.get('cache_read_input_tokens'), calls=usage.get('calls'))
        if row.get('cost_usd') is not None else None,
        game=dict(game_key=row['game_key'], gameid=row['gameid'], season=row['season'], date=stamp(row['game_date'])[:10],
                  away_team=row['away_team'], home_team=row['home_team'], away_points=game.get('away_points'),
                  home_points=game.get('home_points')),
        created_at=stamp(row.get('created_at')), updated_at=stamp(row.get('updated_at')),
        started_at=stamp(row.get('started_at')), completed_at=stamp(row.get('completed_at')),
        error=dict(code=row.get('error_code'), message=row.get('error'), retryable=bool(row.get('retryable')))
        if row['status'] == 'failed' else None,
        provenance=dict(kind=prediction.get('provenance'), captured_at=prediction.get('captured_at'),
                        scheduled_at=prediction.get('scheduled_at'), generated_at=prediction.get('generated_at'),
                        data_through=prediction.get('data_through'), model_version=prediction.get('model_version'))
        if prediction else None,
        data_limitations=context.get('data_limitations'),
        context_sha256=row.get('context_sha256'),
        evidence=[{key: value for key, value in item.items() if key != 'data'} for item in context['evidence']]
        if context.get('evidence') else None,
        assessment=assessment,
        # The full analytics store, frozen with the context (Analytics tab); older jobs have none.
        analytics=context.get('analytics') if row['status'] == 'complete' else None,
    )


# ------------------------------------------------------------------ worker

def _lock_path():
    from utility.sqlite_sync import PERSONAL
    personal = Path(os.getenv('NCAA_PERSONAL_SQLITE_PATH', str(PERSONAL))).expanduser().resolve()
    return personal.parent / 'locks' / 'game-assessment-worker.lock'


def _acquire_worker_lock():
    path = _lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, 'a')
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def run_worker(stop=None, connect=None, once=False):
    """Process jobs until stopped. Only one process per machine does work."""
    from utility.db import get_db_connection
    stop = stop or _stop
    connect = connect or get_db_connection
    worker_id = f'{os.getpid()}-{uuid.uuid4().hex[:8]}'
    lock = None
    while not stop.is_set():
        if lock is None:
            lock = _acquire_worker_lock()
            if lock is None:
                if once:
                    return
                stop.wait(30)  # Another API/worker process owns the queue.
                continue
            try:
                with closing(connect()) as connection:
                    install(connection)
                    recovered = recover_stale(connection, all_running=True)
                if recovered:
                    LOGGER.warning('Requeued %d interrupted assessment job(s)', len(recovered))
            except Exception:
                LOGGER.exception('Assessment worker could not start; retrying')
                lock.close()
                lock = None
                stop.wait(30)
                continue
        try:
            with closing(connect()) as connection:
                job = claim_next(connection, worker_id)
                if job:
                    process(connection, job, worker_id)
                    continue
        except Exception:
            LOGGER.exception('Assessment worker loop failed; retrying')
        if once:
            break
        _wake.wait(POLL_SECONDS)
        _wake.clear()
    if lock:
        lock.close()


# ------------------------------------------------------------------ every game

AUTO_ASSESS = os.getenv('PIVOT_AUTO_ASSESS', '0').lower() in {'1', 'true', 'yes'}
AUTO_DAYS = int(os.getenv('PIVOT_AUTO_ASSESS_DAYS', '3'))
_auto_thread = None


def has_report(connection, gameid):
    """True once a game has any finished Claude report (any version), so bulk runs never pay twice."""
    return bool(_fetch(connection, """SELECT 1 FROM game_assessment_jobs WHERE gameid=%s AND status='complete'
        AND model_name LIKE 'claude-%%' LIMIT 1""", (str(gameid),), one=True))


def missing_reports(connection, season=None, start=None, end=None):
    """Completed games (oldest first) with no finished Claude report."""
    from scraper.pbp_backfill import completed_games
    games, _ = completed_games(connection, season=season, start=start, end=end)
    return [game for game in games if not has_report(connection, game['gameid'])]


def assess_season(season, start=None, max_games=None, wait_seconds=600, log=print):
    """Write a standard (Haiku) report for every completed game that lacks one,
    one at a time, stopping cleanly at the monthly budget."""
    from utility.db import get_db_connection
    from utility.claude_provider import BudgetExceeded
    done = failed = 0
    with closing(get_db_connection()) as connection:
        install(connection)
        todo = missing_reports(connection, season=season, start=start)
    log(f'{len(todo)} completed games have no report yet.')
    for game in todo[:max_games] if max_games else todo:
        with closing(get_db_connection()) as connection:
            try:
                job, created = create_or_reuse(connection, game['gameid'])
            except BudgetExceeded as error:
                log(f'Stopped: {error.message}')
                break
            except (QueueFull, AssessmentError, ValueError) as error:
                log(f"  skipped {game['date']} {game['away_team']} at {game['home_team']}: {error}")
                failed += 1
                continue
        run_worker(once=True)  # Does the work unless the API's worker holds the queue; then it does.
        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            with closing(get_db_connection()) as connection:
                job = get_job(connection, job['job_id'])
            if job['status'] in TERMINAL:
                break
            time.sleep(5)
        ok = job['status'] == 'complete'
        done += ok
        failed += not ok
        log(f"  {'done' if ok else job['status']}: {game['date']} {game['away_team']} at {game['home_team']}"
            + (f" ({job.get('cost_usd') or 0:.4f} USD)" if ok else f" ({job.get('error')})"))
    log(f'Finished: {done} reports written, {failed} not.')
    return dict(done=done, failed=failed)


def auto_assess_tick(connection, today=None):
    """Queue recent finals without a report into the free queue slots. Returns how many were queued."""
    from utility.util import arizona_today
    from utility.claude_provider import BudgetExceeded
    today = today or arizona_today()
    free = MAX_ACTIVE - active_count(connection)
    queued = 0
    for game in missing_reports(connection, start=str(today - timedelta(days=AUTO_DAYS)), end=str(today)):
        if queued >= free:
            break
        try:
            _, created = create_or_reuse(connection, game['gameid'])
        except BudgetExceeded:
            break
        except (QueueFull, AssessmentError, ValueError):
            continue
        queued += created
    if queued:
        wake()
    return queued


def _auto_loop(stop=None, every=3600, first=60):
    """Queue recent finals a minute after startup, then every hour."""
    from utility.db import get_db_connection
    stop = stop or _stop
    if stop.wait(first):
        return
    while not stop.is_set():
        try:
            with closing(get_db_connection()) as connection:
                queued = auto_assess_tick(connection)
            if queued:
                LOGGER.info('Queued %d recent game(s) for automatic reports', queued)
        except Exception:
            LOGGER.exception('Automatic report queueing failed; retrying next hour')
        stop.wait(every)


def start():
    global _thread
    if os.getenv('GAME_ASSESSMENT_WORKER_ENABLED', '1').lower() in {'0', 'false', 'no'}:
        return
    if _thread is None or not _thread.is_alive():
        _thread = threading.Thread(target=run_worker, name='game-assessment-worker', daemon=True)
        _thread.start()
    global _auto_thread
    if AUTO_ASSESS and (_auto_thread is None or not _auto_thread.is_alive()):
        _auto_thread = threading.Thread(target=_auto_loop, name='pivot-auto-assess', daemon=True)
        _auto_thread.start()


def wake():
    _wake.set()


def _after_fork():
    global _thread, _stop, _wake
    _thread, _stop, _wake = None, threading.Event(), threading.Event()


def main(argv=None):
    parser = argparse.ArgumentParser(description='Postgame assessment jobs')
    parser.add_argument('command', choices=('worker', 'status', 'recover', 'season'))
    parser.add_argument('--season', help='season: the season to assess, e.g. 2026-27')
    parser.add_argument('--start', help='season: first date (YYYY-MM-DD)')
    parser.add_argument('--max-games', type=int, help='season: stop after this many games')
    args = parser.parse_args(argv)
    from dotenv import load_dotenv
    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    from utility.db import get_db_connection
    from utility.claude_provider import provider_status
    if args.command == 'season':
        if not args.season:
            parser.error('season needs --season')
        assess_season(args.season, start=args.start, max_games=args.max_games)
        return
    if args.command == 'worker':
        try:
            run_worker()
        except KeyboardInterrupt:
            pass
        return
    with closing(get_db_connection()) as connection:
        install(connection)
        if args.command == 'recover':
            if _acquire_worker_lock() is None:
                raise SystemExit('A worker is running; it recovers interrupted jobs itself.')
            print(json.dumps(recover_stale(connection, all_running=True)))
            return
        rows = _fetch(connection, '''SELECT job_id, status, stage, mode, gameid, model_name, cost_usd, error_code,
            created_at FROM game_assessment_jobs ORDER BY created_at DESC LIMIT 10''')
        spend = month_spend(connection)
    print(json.dumps(dict(provider=provider_status(), spend=spend, recent_jobs=rows), indent=2, default=str))


atexit.register(_stop.set)
if hasattr(os, 'register_at_fork'):
    os.register_at_fork(after_in_child=_after_fork)

if __name__ == '__main__':
    main()
