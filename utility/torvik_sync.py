"""Keep T-Rank current from this Mac: barttorvik.com refuses GitHub's servers (403 from its CDN), so the desktop app
imports it itself, into the personal database (``utility.sqlite_compat.PERSONAL_TABLES``), which data updates never
replace.

At startup, and once a day while the app stays open, ``sync_once`` compares what is stored with today:

* daily snapshots missing for this season (from its first game through yesterday) come from the time machine;
* today's ratings and this season's player ratings are fetched unless already stored today;
* days the time machine has no snapshot for are remembered (``.local/torvik-sync.json``) and not asked again.

Nothing runs outside the season, and every failure is logged without touching what is stored.
"""
from datetime import date, datetime, timedelta, timezone
import json
import logging
import os
from pathlib import Path
import threading

from utility.util import arizona_today, get_season

LOGGER = logging.getLogger(__name__)
STATE = Path(__file__).resolve().parents[1] / '.local/torvik-sync.json'
CHECK_SECONDS = 6 * 3600
_thread = None
_lock = threading.Lock()


def enabled():
    """On in the desktop app (or with ``NCAA_TORVIK_SYNC=1``); ``NCAA_TORVIK_SYNC=0`` turns it off."""
    flag = os.getenv('NCAA_TORVIK_SYNC')
    if flag is not None:
        return flag == '1'
    return os.getenv('NCAA_DESKTOP') == '1'


def _state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def _save(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=1, sort_keys=True))


def plan(connection, today, unavailable=()):
    """What is out of date: ``dict(season, backfill=[days], today=bool, players=bool)``, or None out of season."""
    from utility.torvik import TORVIK_SCHEMA_SQL
    season = get_season(today)
    with connection.cursor() as cursor:
        cursor.execute(TORVIK_SCHEMA_SQL)
        cursor.execute("SELECT MIN(game_date), MAX(game_date) FROM game_broadcasts WHERE source='espn' AND season=%s", (season,))
        first, last = cursor.fetchone()
        if not first or str(first)[:10] > today.isoformat() or str(last)[:10] < (today - timedelta(days=3)).isoformat():
            connection.commit()
            return None  # Before the first game or after the last: nothing new to rate.
        cursor.execute('SELECT DISTINCT ranking_date FROM torvik_ratings WHERE season=%s', (season,))
        stored = {str(row[0])[:10] for row in cursor.fetchall()}
        cursor.execute('SELECT MAX(fetched_at) FROM torvik_players WHERE season=%s', (season,))
        players_at = cursor.fetchone()[0]
    connection.commit()
    start = date.fromisoformat(str(first)[:10])
    days = [start + timedelta(days=n) for n in range((today - start).days)]
    missing = [d for d in days if d.isoformat() not in stored and d.isoformat() not in set(unavailable)]
    fetched_today = bool(players_at) and _arizona_day(players_at) == today
    return dict(season=season, backfill=missing, today=today.isoformat() not in stored, players=not fetched_today)


def _arizona_day(stamp):
    from utility.util import ARIZONA_TIMEZONE
    moment = datetime.fromisoformat(str(stamp).replace('Z', '+00:00'))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(ARIZONA_TIMEZONE).date()


def sync_once(today=None, run=None):
    """Bring T-Rank up to date; returns what was done (or why nothing was)."""
    from scraper import torvik_scraper
    from utility.db import get_db_connection
    run = run or torvik_scraper.main
    today = today or arizona_today()
    with _lock:
        state = _state()
        with get_db_connection() as connection:
            work = plan(connection, today, state.get('unavailable', []))
        if work is None:
            return dict(status='off_season')
        if not work['backfill'] and not work['today'] and not work['players']:
            return dict(status='current', season=work['season'])
        done = dict(status='updated', season=work['season'], backfilled=0)
        if work['backfill']:
            first, last = work['backfill'][0], work['backfill'][-1]
            run(['--backfill', first.isoformat(), '--through', last.isoformat(), '--skip-players'])
            with get_db_connection() as connection:
                after = plan(connection, today, state.get('unavailable', []))
            still = [d.isoformat() for d in (after or {}).get('backfill', [])]
            done['backfilled'] = len(work['backfill']) - len(still)
            # What the time machine still lacks after asking is a day it doesn't have (e.g. before its season opens).
            state['unavailable'] = sorted(set(state.get('unavailable', [])) | set(still))
            _save(state)
        if work['today'] or work['players']:
            run([] if work['players'] else ['--skip-players'])
        return done


def _loop(stop):
    while not stop.is_set():
        try:
            result = sync_once()
            LOGGER.warning('T-Rank sync: %s', result)
        except Exception:  # noqa: BLE001 - never take the app down over an optional rating
            LOGGER.exception('T-Rank sync failed; stored ratings are unchanged')
        stop.wait(CHECK_SECONDS)


def start():
    """Run the sync in the background (desktop app only); the API serves immediately."""
    global _thread
    if not enabled() or (_thread and _thread.is_alive()):
        return None
    stop = threading.Event()
    _thread = threading.Thread(target=_loop, args=(stop,), name='torvik-sync', daemon=True)
    _thread.start()
    return stop
