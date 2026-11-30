"""Where the TV's video player is: Android's media session for the app in front (state, position, speed).

Players publish a ``PlaybackState`` when playback starts, pauses, seeks or buffers: a position and the TV's uptime
clock (``updated``) when it was true, and a speed to run it on from there. Reading it over ADB (one shell call) lets
Pivot follow the video itself instead of a timer, so pauses, buffering, rewinds and skips carry over by themselves.

``read`` answers in this Mac's clock: ``position`` (ms into the video) as of ``at`` (epoch ms), and ``speed`` to run it
on (0 when paused). Calls within ``CACHE_SECONDS`` share one ADB call, since the TV and Mac panels both ask.
"""
import re
import threading
import time

CACHE_SECONDS = 1.0
PLAYABLE = {'PLAYING', 'PAUSED', 'BUFFERING', 'FAST_FORWARDING', 'REWINDING'}
SHELL = 'cat /proc/uptime; dumpsys activity activities | grep -m1 topResumedActivity; dumpsys media_session'

_STATE = re.compile(r'state=PlaybackState \{state=(\w+)\(\d+\), position=(-?\d+), .*?speed=(-?[\d.]+), updated=(\d+)')
_FRONT = re.compile(r'topResumedActivity=ActivityRecord\{\S+ \S+ ([\w.]+)/')
_lock = threading.Lock()
_cache = {}


def parse(text, now_ms):
    """``{package, state, position, speed, at}`` for the session to follow, or None.

    The app in front wins; otherwise any active session that's playing or paused. ``position`` is run on to
    ``now_ms`` from the TV's uptime when it was published.
    """
    lines = text.splitlines()
    try:
        uptime_ms = float(lines[0].split()[0]) * 1000
    except (IndexError, ValueError):
        return None
    front = _FRONT.search(text)
    front = front[1] if front else None
    sessions, current = [], None
    for line in lines:
        line = line.strip()
        if line.startswith('package='):
            current = dict(package=line.split('=', 1)[1], active=False)
            sessions.append(current)
        elif current is not None and line.startswith('active='):
            current['active'] = line.endswith('true')
        elif current is not None and 'state=PlaybackState' in line:
            match = _STATE.search(line)
            if match:
                current.update(state=match[1], position=int(match[2]), speed=float(match[3]), updated=int(match[4]))
    usable = [s for s in sessions if s.get('state') in PLAYABLE and s['active']]
    chosen = next((s for s in usable if s['package'] == front), None) or (usable[0] if usable else None)
    if not chosen:
        return None
    speed = chosen['speed'] if chosen['state'] == 'PLAYING' else 0.0
    position = chosen['position'] + speed * max(0.0, uptime_ms - chosen['updated'])
    return dict(package=chosen['package'], state=chosen['state'], position=round(position), speed=speed, at=round(now_ms))


def read(host, make_tv=None, clock=time.time):
    """The remembered TV's player, cached briefly; None when nothing's playing or the TV doesn't answer."""
    from utility.tv_adb import AdbError, Tv
    now = clock()
    with _lock:
        hit = _cache.get(host)
        if hit and now - hit[0] < CACHE_SECONDS:
            return hit[1]
    try:
        text = (make_tv or Tv)(host).call('shell', SHELL, timeout=5)
        state = parse(text, (now + clock()) / 2 * 1000)  # the TV read its clock somewhere in the call: take the middle
    except (AdbError, OSError, ValueError):
        state = None
    with _lock:
        _cache[host] = (now, state)
    return state
