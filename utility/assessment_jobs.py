"""Durable, single-worker background jobs for local postgame assessments.

Jobs live in the attached personal SQLite database (``game_assessment_jobs``)
so they survive API restarts and data-snapshot refreshes and are never
published. HTTP handlers only enqueue and read jobs; one worker thread per
machine (guarded by a process-wide file lock) claims queued jobs with a
conditional UPDATE, builds and freezes the evidence packet, calls the hosted model and
stores the validated result.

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
import uuid

from utility.game_assessment import (ASSESSMENT_MODEL, CONTEXT_VERSION, PROMPT_VERSION, AssessmentError,
                                     ContextUnavailable, clean_question, context_digest, generate_assessment)

LOGGER = logging.getLogger(__name__)
MIGRATION = Path(__file__).resolve().parents[1] / 'migrations/20261113_game_assessment_jobs.sql'
ACTIVE = ('queued', 'running')
TERMINAL = ('complete', 'failed', 'cancelled')
STAGES = ('queued', 'building_context', 'generating', 'validating', 'rule_engine', 'complete', 'failed', 'cancelled')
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
        cursor.execute(MIGRATION.read_text())
    connection.commit()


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


def create_or_reuse(connection, gameid, question=None, regenerate=False, model=None, resolve=None):
    """Return ``(job, created)``. Repeated clicks reuse the active job."""
    from utility.game_assessment_context import resolve_game
    model = model or ASSESSMENT_MODEL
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
    job_id, now = uuid.uuid4().hex, _now()
    try:
        _execute(connection, '''INSERT INTO game_assessment_jobs
            (job_id, dedupe_key, game_key, gameid, season, game_date, away_team, home_team, question, model_name,
             context_version, prompt_version, status, stage, attempts, created_at, updated_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'queued','queued',0,%s,%s)''',
                 (job_id, key, game['game_key'], str(game['gameid']), game['season'], game['date'], game['away_team'],
                  game['home_team'], question, model, CONTEXT_VERSION, PROMPT_VERSION, now, now))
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
    return _owned_update(connection, job_id, worker_id, "status='complete', stage='complete', assessment_json=%s, completed_at=%s",
                         (assessment, _now()))


def fail(connection, job_id, worker_id, code, message, retryable=True):
    return _owned_update(connection, job_id, worker_id,
                         "status='failed', stage='failed', error_code=%s, error=%s, retryable=%s, completed_at=%s",
                         (code, message[:500], bool(retryable), _now()))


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


# Provider failures that switch to the deterministic rule engine instead of failing.
FALLBACK_CODES = frozenset(code.strip() for code in os.getenv(
    'GAME_ASSESSMENT_FALLBACK', 'rate_limited,quota_exceeded,provider_unavailable,generation_timeout,'
    'missing_token,invalid_output').split(',') if code.strip())
FALLBACK_REASONS = {
    'rate_limited': 'The AI model was rate-limited',
    'quota_exceeded': 'The AI provider quota is used up',
    'provider_unavailable': 'The AI provider was unavailable',
    'generation_timeout': 'The AI model timed out',
    'missing_token': 'No AI provider key is configured',
    'invalid_output': 'The AI model could not produce a report that passed validation',
}


def _assess(connection, job, worker_id, context, generate):
    from utility.rule_assessment import rule_assessment
    report = lambda stage: set_stage(connection, job['job_id'], worker_id, stage)
    if os.getenv('GAME_ASSESSMENT_ENGINE', 'model').lower() == 'rules':
        report('rule_engine')
        return rule_assessment(context, job.get('question'), reason='rules_only')
    try:
        assessment = generate(context, model=job['model_name'], timeout=TIMEOUT, on_stage=report)
        # Keep the richer notes view available for model reports as well. The
        # notes are deterministic and use the same frozen evidence packet.
        try:
            assessment['scout_notes'] = rule_assessment(context).get('scout_notes')
        except AssessmentError:
            pass
        return assessment
    except AssessmentError as error:
        if error.code not in FALLBACK_CODES:
            raise
        LOGGER.warning('Assessment %s fell back to the rule engine: %s', job['job_id'], error.code)
        report('rule_engine')
        return rule_assessment(context, job.get('question'), reason=error.code)


def process(connection, job, worker_id, build_context=None, generate=generate_assessment):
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
        else:
            set_stage(connection, job_id, worker_id, 'generating')
        assessment = _assess(connection, job, worker_id, context, generate)
        finish(connection, job_id, worker_id, assessment)
    except AssessmentError as error:
        connection.rollback()
        fail(connection, job_id, worker_id, error.code, error.message, error.retryable)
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
    from utility.rule_assessment import NOTES_VERSION
    stale = assessment and (assessment.get('scout_notes') or {}).get('version') != NOTES_VERSION
    if stale and context:
        try:
            from utility.rule_assessment import rule_assessment
            assessment = dict(assessment, scout_notes=rule_assessment(context).get('scout_notes'))
        except Exception:
            pass
    return dict(
        job_id=row['job_id'], status=row['status'], stage=row['stage'], terminal=row['status'] in TERMINAL,
        attempts=row.get('attempts'), model=row['model_name'], question=row.get('question'),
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
        fallback=dict(code=(row.get('assessment_json') or {}).get('fallback_reason'),
                      message=FALLBACK_REASONS.get((row.get('assessment_json') or {}).get('fallback_reason')))
        if row['status'] == 'complete' and (row.get('assessment_json') or {}).get('generator') == 'rules' else None,
    )


def export_training(connection, out, edited=None):
    """Write validated jobs as chat-format SFT rows for fine-tuning.

    Only complete jobs whose stored assessment still passes the current
    validator are exported. ``edited`` optionally maps job IDs to user-corrected
    assessments (e.g. exported from the browser notebook) that replace the
    model's answer. Review the file before uploading it anywhere.
    """
    from utility.game_assessment import training_example, validate_assessment
    rows = _fetch(connection, '''SELECT job_id, context_json, assessment_json FROM game_assessment_jobs
        WHERE status='complete' ORDER BY completed_at''')
    path = Path(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    written, skipped = 0, 0
    with open(path, 'w') as stream:
        for row in rows:
            assessment = (edited or {}).get(row['job_id']) or row['assessment_json']
            try:
                candidate = dict(assessment)
                validate_assessment(candidate, row['context_json'])
            except Exception:
                skipped += 1
                continue
            stream.write(json.dumps(training_example(row['context_json'], candidate), ensure_ascii=False) + '\n')
            written += 1
    return dict(path=str(path), examples=written, skipped=skipped)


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


def start():
    global _thread
    if os.getenv('GAME_ASSESSMENT_WORKER_ENABLED', '1').lower() in {'0', 'false', 'no'}:
        return
    if _thread is None or not _thread.is_alive():
        _thread = threading.Thread(target=run_worker, name='game-assessment-worker', daemon=True)
        _thread.start()


def wake():
    _wake.set()


def _after_fork():
    global _thread, _stop, _wake
    _thread, _stop, _wake = None, threading.Event(), threading.Event()


def main(argv=None):
    parser = argparse.ArgumentParser(description='Postgame assessment jobs')
    parser.add_argument('command', choices=('worker', 'status', 'recover', 'export-training'))
    parser.add_argument('--out', default=str(Path(__file__).resolve().parents[1] / '.local/training/game_assessments.jsonl'))
    args = parser.parse_args(argv)
    from dotenv import load_dotenv
    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    from utility.db import get_db_connection
    from utility.game_assessment import provider_status
    if args.command == 'worker':
        try:
            run_worker()
        except KeyboardInterrupt:
            pass
        return
    with closing(get_db_connection()) as connection:
        install(connection)
        if args.command == 'export-training':
            print(json.dumps(export_training(connection, args.out)))
            return
        if args.command == 'recover':
            if _acquire_worker_lock() is None:
                raise SystemExit('A worker is running; it recovers interrupted jobs itself.')
            print(json.dumps(recover_stale(connection, all_running=True)))
            return
        rows = _fetch(connection, '''SELECT job_id, status, stage, gameid, model_name, error_code, created_at
            FROM game_assessment_jobs ORDER BY created_at DESC LIMIT 10''')
    print(json.dumps(dict(provider=provider_status(), recent_jobs=rows), indent=2, default=str))


atexit.register(_stop.set)
if hasattr(os, 'register_at_fork'):
    os.register_at_fork(after_in_child=_after_fork)

if __name__ == '__main__':
    main()
