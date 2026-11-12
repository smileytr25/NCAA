"""Archive upcoming forecasts in a low-priority process, independently of HTTP."""
import argparse
import atexit
from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import threading

from utility.db import get_db_connection
from utility.util import arizona_today, ARIZONA_TIMEZONE

LOGGER = logging.getLogger(__name__)
LOCK_ID = 726430113
INTERVAL = 300
BATCH_SIZE = 25
_thread = None
_stop = threading.Event()


def deadline(game):
    """Unknown times must be captured before the local game day begins."""
    scheduled = game.get('espn_scheduled_at')
    if scheduled:
        return datetime.fromisoformat(str(scheduled).replace('Z', '+00:00'))
    return datetime.combine(game['date'], time.min, ARIZONA_TIMEZONE)


def collect(**options):
    # A dedicated lock connection remains transaction scoped for Neon pooling.
    # It never reads schedule tables or runs DDL while forecasts are computed.
    with closing(get_db_connection()) as lock:
        with lock:
            with lock.cursor() as cursor:
                cursor.execute('SELECT pg_try_advisory_xact_lock(%s)', (LOCK_ID,))
                if not cursor.fetchone()[0]:
                    if options.get('strict'):
                        raise RuntimeError('Another pregame archive batch is running; retry this job')
                    return
            return _collect(**options)


def _collect(start_date=None, end_date=None, batch_size=BATCH_SIZE, strict=False, allow_missed_deadlines=False):
    from psycopg2.extras import RealDictCursor
    from utility.game_broadcasts import attach_broadcasts, name_key
    from utility.model_evaluation import archive_pregame
    from modeling.data import load_history, load_net_rankings, load_pregame_kenpom, game_location
    from modeling.adjusted_efficiency import AdjustedEfficiencyModel
    from modeling.game_prediction import get_or_create_prediction, default_prediction
    from modeling.form_projection import estimate_matchup
    from botocore.exceptions import BotoCoreError, ClientError

    today = arizona_today()
    start_date = start_date or today
    end_date = end_date or today + timedelta(days=2)
    summary = dict(scheduled=0, already_archived=0, archived=0, missed_deadline=0, failed=0, deferred=0)
    with closing(get_db_connection()) as connection:
        # Limit background database work instead of letting it queue indefinitely.
        with connection.cursor() as cursor:
            cursor.execute("SET statement_timeout='15s'")
            cursor.execute("SET lock_timeout='2s'")
        connection.commit()
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute('''SELECT DISTINCT gameid,date,season,team AS away_team,opponent AS home_team
                FROM display_schedule WHERE location='away' AND date BETWEEN %s AND %s
                ORDER BY date,gameid''', (start_date, end_date))
            games = [dict(row) for row in cursor.fetchall()]
            cursor.execute('SELECT * FROM display_broadcasts WHERE game_date BETWEEN %s AND %s',
                           (start_date, end_date))
            listings = cursor.fetchall()
            cursor.execute("SELECT source_name,canonical_name FROM name_mappings WHERE mapping_type='team'")
            mappings = cursor.fetchall()
            cursor.execute('SELECT game_date,pair_key FROM model_prediction_archive WHERE game_date BETWEEN %s AND %s AND captured_at < scheduled_at',
                           (start_date, end_date))
            archived = {(r['game_date'], r['pair_key']) for r in cursor.fetchall()}
            cursor.execute("SELECT season,team FROM conferences WHERE conference <> 'Not D1'")
            members = {(r['season'], r['team']) for r in cursor.fetchall()}
        connection.commit()
        attach_broadcasts(games, listings, mappings, score_cutoff=today)
        inputs = {}
        summary['scheduled'] = len(games)
        attempted = 0
        for game in games:
            pair = '|'.join(sorted((name_key(game['away_team']), name_key(game['home_team']))))
            if (game['date'], pair) in archived:
                summary['already_archived'] += 1
                continue
            if game.get('espn_status_state') in {'in', 'post'} or deadline(game) <= datetime.now(timezone.utc):
                summary['missed_deadline'] += 1
                LOGGER.warning('Cannot verify pregame forecast after deadline: %s', game['gameid'])
                continue
            if batch_size is not None and attempted >= batch_size:
                summary['deferred'] += 1
                continue
            attempted += 1
            try:
                day = game['date']
                if day not in inputs:
                    history = load_history(connection, day)
                    net = load_net_rankings(connection, day)
                    kenpom = load_pregame_kenpom(connection, day)
                    try:
                        model = AdjustedEfficiencyModel(history) if not history.empty else None
                    except ValueError:
                        model = None
                    inputs[day] = history, net, kenpom, model
                    connection.commit()
                history, net, kenpom, model = inputs[day]
                location = 'neutral' if game.get('neutral_site') is True else game_location(connection, game['gameid'], game['away_team'], 'away')
                try:
                    prediction = get_or_create_prediction(game['away_team'], game['home_team'], str(day), location,
                        connection, history, net, model, kenpom_rankings=kenpom)
                except (FileNotFoundError, ClientError, BotoCoreError, OSError, KeyError, IndexError, ValueError):
                    connection.rollback()
                    try:
                        prediction = estimate_matchup(game['away_team'], game['home_team'], location, history)
                    except (ValueError, KeyError, IndexError):
                        prediction = default_prediction(game['away_team'], game['home_team'], location,
                            (game['season'], game['away_team']) in members,
                            (game['season'], game['home_team']) in members)
                # A conservative midnight deadline also covers games whose TV
                # feed has no tipoff time; it never admits an in-game forecast.
                snapshot = dict(game, espn_scheduled_at=deadline(game).isoformat())
                archive_pregame(connection, snapshot, prediction)
                with connection.cursor() as cursor:
                    cursor.execute("""SELECT EXISTS(SELECT 1 FROM model_prediction_archive
                        WHERE game_date=%s AND pair_key=%s AND captured_at < scheduled_at)""",
                        (game['date'], pair))
                    if not cursor.fetchone()[0]:
                        raise RuntimeError('Forecast was not saved before its pregame deadline')
                connection.commit()
                archived.add((game['date'], pair))
                summary['archived'] += 1
                LOGGER.warning('Archived pregame forecast: %s', game['gameid'])
            except Exception:
                connection.rollback()
                summary['failed'] += 1
                LOGGER.exception('Pregame archive failed for %s; next batch will retry', game['gameid'])
    LOGGER.warning('Pregame archive coverage: %s', json.dumps(summary, sort_keys=True))
    if summary['missed_deadline'] and allow_missed_deadlines:
        LOGGER.warning('Past-deadline games cannot be recovered as verified pregame forecasts; publishing available coverage.')
    if strict and (summary['failed'] or summary['deferred'] or (summary['missed_deadline'] and not allow_missed_deadlines)):
        raise RuntimeError('Incomplete verified pregame coverage: ' + json.dumps(summary, sort_keys=True))
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--date', type=date.fromisoformat, help='Only this Arizona game date (YYYY-MM-DD)')
    parser.add_argument('--all-games', action='store_true', help='Process the entire date range without the background batch limit')
    parser.add_argument('--strict', action='store_true', help='Fail if any scheduled game lacks a verified archive')
    parser.add_argument('--allow-missed-deadlines', action='store_true', help='Report permanent deadline misses without failing; strict mode still fails on errors and deferred games')
    args = parser.parse_args(argv)
    from dotenv import load_dotenv
    from utility.model_evaluation import install_archive
    load_dotenv()
    with closing(get_db_connection()) as connection:
        install_archive(connection)
    options = dict(strict=args.strict)
    if args.allow_missed_deadlines:
        options['allow_missed_deadlines'] = True
    if args.date:
        options.update(start_date=args.date, end_date=args.date)
    if args.all_games:
        options['batch_size'] = None
    return collect(**options)


def _run():
    if _stop.wait(45):
        return
    while not _stop.is_set():
        try:
            env = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
            subprocess.run([sys.executable, '-u', '-m', 'utility.pregame_worker'],
                cwd=Path(__file__).resolve().parents[1], env=env, check=True, timeout=240)
        except (subprocess.SubprocessError, OSError):
            LOGGER.exception('Pregame background batch failed; will retry')
        if _stop.wait(INTERVAL):
            return


def start():
    global _thread
    if os.getenv('PREGAME_ARCHIVING_ENABLED', '0').lower() in {'0', 'false', 'no'}:
        return
    if _thread is None or not _thread.is_alive():
        _thread = threading.Thread(target=_run, name='pregame-archive', daemon=True)
        _thread.start()


def _after_fork():
    global _thread, _stop
    _thread, _stop = None, threading.Event()
    start()


atexit.register(_stop.set)
if __name__ == '__main__':
    try:
        os.nice(10)
    except PermissionError:
        pass  # Some managed hosts prohibit changing process priority.
    logging.basicConfig(level=logging.WARNING)
    main()
elif hasattr(os, 'register_at_fork'):
    os.register_at_fork(after_in_child=_after_fork)
