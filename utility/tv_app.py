"""Courtside as an app on the Google TV: in the apps row, full screen, driven with the remote.

It's the same APK as the Pivot overlay (``tv/``), whose ``CourtsideActivity`` loads ``http://127.0.0.1:4310/`` on
the TV. That address is this Mac's server through an ADB reverse tunnel, so the server stays bound to this Mac and
nothing is opened on the network. The TV side is always 4310 whatever port the Mac serves on.

A tunnel lasts only as long as ADB's connection to the TV (a TV that sleeps or loses Wi-Fi drops it), so once a TV
is set up its address is remembered in ``.local/tv-app.json`` and a keeper thread reconnects it every few seconds
while Courtside runs. The TV app shows a waiting screen until then and connects by itself.
"""
import json
import shlex
import logging
import threading
import time
from pathlib import Path

from utility.roku import RokuError, safe_host
from utility.tv_adb import AdbError, Tv
from utility.tv_pivot import PACKAGE, ensure_installed

TV_PORT = 4310  # The port the TV app loads (CourtsideActivity.HOME).
ACTIVITY = f'{PACKAGE}/.CourtsideActivity'
STATE = Path(__file__).resolve().parents[1] / '.local' / 'tv-app.json'
KEEP_EVERY = 15

log = logging.getLogger(__name__)
_keeper = None
_lock = threading.Lock()


def remembered():
    try:
        return json.loads(STATE.read_text()).get('host') or None
    except (OSError, ValueError):
        return None


def remember(host):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    if host:
        STATE.write_text(json.dumps({'host': host}))
    else:
        STATE.unlink(missing_ok=True)


def tunnel(tv, port):
    """Point the TV's 127.0.0.1:4310 at this Mac's server (left alone when it already is)."""
    wanted = f'tcp:{TV_PORT} tcp:{int(port)}'
    if wanted not in tv.call('reverse', '--list'):
        tv.call('reverse', f'tcp:{TV_PORT}', f'tcp:{int(port)}')


def set_up(host, port, open_now=True, tv=None):
    """Install (or update) the TV app, open the tunnel, remember the TV, and start the app unless ``open_now`` is off."""
    host = safe_host(host)
    tv = tv or Tv(host)
    tv.connect()
    ensure_installed(tv)
    tunnel(tv, port)
    remember(host)
    start_keeper(port)
    if open_now:
        out = tv.call('shell', 'am', 'start', '-n', ACTIVITY, *fallback_extras(host))
        if 'Error' in out:
            raise AdbError(f'The TV didn’t open Courtside: {out.strip()[-160:]}')
    return dict(host=host, opened=open_now)


def forget():
    remember(None)


def status():
    return dict(host=remembered())


def keep_once(port, make_tv=Tv):
    """One keeper pass: reconnect the remembered TV and its tunnel; True when it's up."""
    host = remembered()
    if not host:
        return False
    try:
        tv = make_tv(host)
        tv.connect()
        tunnel(tv, port)
        return True
    except (AdbError, RokuError, OSError) as error:  # TV off or asleep: try again next pass.
        log.debug('TV app tunnel to %s is down: %s', host, error)
        return False


def start_keeper(port):
    """Keep the remembered TV's tunnel up while this server runs (one thread per process)."""
    global _keeper
    with _lock:
        if _keeper and _keeper.is_alive():
            return
        def loop():
            while True:
                keep_once(port)
                time.sleep(KEEP_EVERY)
        _keeper = threading.Thread(target=loop, name='tv-app-tunnel', daemon=True)
        _keeper.start()


# ---- Watch with Pivot: YouTube TV plays the game, then Pivot slides out beside it ----
#
# Run here, not from the TV app's page: once YouTube TV is in front, Android pauses the Courtside app, so the page
# couldn't make the second call. One watch runs at a time; its progress is kept for the page to show when it can.

_watch = {'state': 'idle'}
_watch_lock = threading.Lock()
_watch_title = None  # "Kansas at Kentucky": shown by the Mac app's Pivot menu while the TV watches.


def watch_status():
    with _watch_lock:
        return dict(_watch)


def _set_watch(**values):
    with _watch_lock:
        _watch.clear()
        _watch.update(values, title=_watch_title, updated=time.time())


def run_watch(host, gameid, query, replay, port, play=None, pivot=None):
    """Play the game in YouTube TV (from the beginning when ``replay``), then show Pivot for it beside the video."""
    from utility import tv_pivot
    from utility.tv_adb import play_youtube_tv
    play = play or play_youtube_tv
    pivot = pivot or tv_pivot.show
    try:
        _set_watch(state='playing', gameid=gameid)
        play(host, query, replay=replay)
        _set_watch(state='pivot', gameid=gameid)
        placed = pivot(host, gameid, port)
        _set_watch(state='done', gameid=gameid, side_by_side=bool(placed and placed.get('side_by_side')))
    except (AdbError, RokuError, OSError, ValueError) as error:
        _set_watch(state='error', gameid=gameid, error=str(error))


def start_watch(gameid, query, replay, port, host=None, run=run_watch, title=None):
    """Start Watch with Pivot on the TV the app is set up on; raises AdbError when it can't start.

    The status (``watch_status``) carries ``title`` so the Mac app can put up its Pivot menu for the game too.
    """
    global _watch_title
    host = host or remembered()
    if not host:
        raise AdbError('Set up Courtside on this TV from the Mac first (Settings › Watch on your TV)')
    if not tv_pivot_game_id(gameid):
        raise AdbError('No game to watch')
    with _watch_lock:
        busy = _watch.get('state') in ('playing', 'pivot') and time.time() - _watch.get('updated', 0) < 180
    if busy:
        raise AdbError('The TV is already opening a game')
    _watch_title = str(title or query or '')[:120] or None
    _set_watch(state='playing', gameid=gameid)
    threading.Thread(target=run, args=(host, gameid, query, bool(replay), port), name='tv-watch', daemon=True).start()
    return watch_status()


def tv_pivot_game_id(gameid):
    from utility.tv_pivot import GAME_ID
    return bool(GAME_ID.match(str(gameid or '')))


# ---- The cloud server: where the TV app goes when the Mac is off ----

CLOUD = Path(__file__).resolve().parents[1] / '.local' / 'cloud.json'


def cloud_server():
    """``{url, key}`` of the cloud server Courtside runs on (deploy/cloud), or None before it's set up."""
    try:
        data = json.loads(CLOUD.read_text())
        return data if data.get('url', '').startswith('https://') and data.get('key') else None
    except (OSError, ValueError):
        return None


def static_site(remote=None):
    """The static site's address (GitHub Pages for this repository: .github/workflows/static-site.yml), or None."""
    import re
    import subprocess
    if remote is None:
        try:
            remote = subprocess.run(['git', 'remote', 'get-url', 'origin'], cwd=CLOUD.parents[1], capture_output=True,
                                    text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None
    found = re.search(r'github\.com[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$', remote or '')
    return f'https://{found.group(1).lower()}.github.io/{found.group(2)}' if found else None


def fallback():
    """Where the TV app goes when the Mac is off: ``{url, key}`` of a cloud server, else the static site (no key)."""
    server = cloud_server()
    if server:
        return server
    site = static_site()
    return {'url': site, 'key': ''} if site else None


def mac_address(tv_host):
    """This Mac's address on the network it reaches ``tv_host`` by (no packet is sent), or None."""
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect((safe_host(tv_host), 5555))
            return probe.getsockname()[0]
    except (OSError, RokuError):
        return None


def fallback_extras(tv_host=None):
    """The ``am start`` extras for the TV app: its fallback for when the Mac is off (a cloud server or the static
    site), and this Mac's address, so Watch with Pivot can tell "Courtside isn't open" from "the Mac is off"."""
    server = fallback()
    extras = ['--es', 'cloud', shlex.quote(server['url']), '--es', 'key', shlex.quote(server['key'])] if server else []
    mac = mac_address(tv_host) if tv_host else None
    return extras + (['--es', 'mac', mac] if mac else [])


def point_tv(host=None, tv=None):
    """Store the fallback (a cloud server and its key, or the static site) in the TV app, for when the Mac is off."""
    server = fallback()
    if not server:
        raise AdbError('No cloud server or static site to point the TV at')
    host = safe_host(host or remembered())
    tv = tv or Tv(host)
    tv.connect()
    ensure_installed(tv)
    out = tv.call('shell', 'am', 'start', '-n', ACTIVITY, *fallback_extras(host))
    if 'Error' in out:
        raise AdbError(f'The TV didn’t take the cloud server: {out.strip()[-160:]}')
    return dict(host=host, cloud=server['url'])


def exit_watch(host=None, tv=None):
    """Done watching (the X on Pivot's panel): close Pivot, quit YouTube TV, and bring Courtside back to the screen
    you left (the TV app is still there underneath, so it opens where it was, without reloading)."""
    from utility.tv_adb import YOUTUBE_TV
    from utility.tv_pivot import SERVICE
    host = safe_host(host or remembered())
    tv = tv or Tv(host)
    tv.connect()
    tv.call('shell', 'am', 'stopservice', '-n', SERVICE)
    tv.call('shell', 'am', 'force-stop', YOUTUBE_TV)
    tv.call('shell', 'am', 'start', '-n', ACTIVITY)
    _set_watch(state='idle')
    return dict(host=host, closed=True)
