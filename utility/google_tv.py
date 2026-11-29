"""Open a streaming app on a Google TV (or other Android TV) on the local network.

Uses the Android TV Remote protocol v2 (the one the Google TV phone app uses) through
``androidtvremote2``: a one-time pairing, where the TV shows a code that is typed into
Courtside, then a TLS connection that launches an app by its package name. Apps are opened by package, not
by web link: a Google TV hands a https://tv.youtube.com link to its built-in browser
rather than the YouTube TV app, so the game is found in the app.

Discovery uses mDNS (``_androidtvremote2._tcp``) through ``zeroconf``. The client
certificate lives in ``.local/google-tv/`` (git-ignored). Only private-network addresses
are contacted. Both libraries are imported lazily so the rest of Courtside runs without them.
"""
import asyncio
import threading
from pathlib import Path

from utility.roku import safe_host

ROOT = Path(__file__).resolve().parents[1]
CERT_DIR = ROOT / '.local' / 'google-tv'
CLIENT_NAME = 'Courtside'
SERVICE_TYPE = '_androidtvremote2._tcp.local.'
TIMEOUT = 8

# Courtside service id -> Android TV packages to try, in order. A TV rejects a package it does not have, and
# YouTube TV is not always a separate app on Google TV: its channels can live in the main YouTube app instead.
APPS = {
    'youtube_tv': ['com.google.android.youtube.tvunplugged', 'com.google.android.youtube.tv'],
    'espn': ['com.espn.gtv', 'com.espn.score_center'],
    'fubo': ['tv.fubo.mobile', 'com.fubo.firetv.screen'],
    'peacock': ['com.peacocktv.peacockandroid'],
    'hbo_max': ['com.wbd.stream', 'com.hbo.hbonow'],
    'paramount_plus': ['com.cbs.ott', 'com.cbs.app'],
}
NAMES = {'youtube_tv': 'YouTube TV', 'espn': 'ESPN', 'fubo': 'Fubo', 'peacock': 'Peacock', 'hbo_max': 'HBO Max',
         'paramount_plus': 'Paramount+'}
OPEN_WAIT = 4.0  # Seconds to wait for the TV to report the app in the foreground.


class GoogleTVError(Exception):
    pass


def _library():
    try:
        from androidtvremote2 import AndroidTVRemote, CannotConnect, ConnectionClosed, InvalidAuth
    except ImportError:
        raise GoogleTVError('Google TV support isn’t installed yet. Restart Courtside to install it.') from None
    return AndroidTVRemote, CannotConnect, ConnectionClosed, InvalidAuth


_loop = None
_loop_lock = threading.Lock()
_pending = {}


def _run(coroutine, timeout=TIMEOUT):
    """Run ``coroutine`` on one long-lived event loop (pairing spans two requests on the same connection)."""
    global _loop
    with _loop_lock:
        if _loop is None:
            _loop = asyncio.new_event_loop()
            threading.Thread(target=_loop.run_forever, name='google-tv', daemon=True).start()
    try:
        return asyncio.run_coroutine_threadsafe(coroutine, _loop).result(timeout)
    except TimeoutError:
        raise GoogleTVError('The TV didn’t answer in time. Make sure it’s on.') from None


def _remote(host, watch_apps=False):
    AndroidTVRemote, *_ = _library()
    CERT_DIR.mkdir(parents=True, exist_ok=True)
    # The IME channel is what reports the foreground app, which is how a launch is confirmed.
    return AndroidTVRemote(CLIENT_NAME, str(CERT_DIR / 'cert.pem'), str(CERT_DIR / 'key.pem'), safe_host(host),
                           loop=_loop, enable_ime=watch_apps)


def packages_for(service):
    if service not in APPS:
        raise GoogleTVError('That service can’t be opened on a Google TV')
    return APPS[service]


def discover(wait=3.0):
    """Android TVs advertising the remote service on this network: ``[{host, name}]``."""
    try:
        from zeroconf import ServiceBrowser, Zeroconf
    except ImportError:
        raise GoogleTVError('Google TV support isn’t installed yet. Restart Courtside to install it.') from None
    found = {}

    class Listener:
        def add_service(self, zc, kind, name):
            info = zc.get_service_info(kind, name, timeout=1500)
            for address in (info.parsed_addresses() if info else []):
                try:
                    found.setdefault(safe_host(address), name.removesuffix('.' + SERVICE_TYPE))
                except Exception:  # noqa: BLE001 - skip IPv6 and public addresses
                    continue

        update_service = add_service

        def remove_service(self, *args):
            pass

    zc = Zeroconf()
    try:
        ServiceBrowser(zc, SERVICE_TYPE, Listener())
        threading.Event().wait(wait)
    finally:
        zc.close()
    return [dict(host=host, name=name) for host, name in found.items()]


def start_pairing(host):
    """Ask the TV to show a pairing code."""
    _, CannotConnect, ConnectionClosed, _ = _library()

    async def start():
        remote = _remote(host)
        await remote.async_generate_cert_if_missing()
        await remote.async_start_pairing()
        return remote
    try:
        _pending[safe_host(host)] = _run(start())
    except (CannotConnect, ConnectionClosed, OSError):
        raise GoogleTVError(f'No Google TV answered at {host}') from None


def finish_pairing(host, code):
    """Send the code shown on the TV; returns the TV's name."""
    _, CannotConnect, ConnectionClosed, InvalidAuth = _library()
    remote = _pending.pop(safe_host(host), None)
    if remote is None:
        raise GoogleTVError('Start pairing again: the TV is no longer waiting for a code')

    async def finish():
        await remote.async_finish_pairing(str(code or '').strip().upper())
        name, _ = await remote.async_get_name_and_mac()
        return name
    try:
        return _run(finish()) or 'Google TV'
    except InvalidAuth:
        raise GoogleTVError('That code didn’t match. Start pairing again for a new one.') from None
    except (CannotConnect, ConnectionClosed, OSError):
        raise GoogleTVError('The TV closed the pairing. Start again.') from None


def launch(host, service, query=None, replay=False):
    """Open ``service`` on the TV; for YouTube TV with a ``query``, search for the game and start it.

    ADB (network debugging) is used when this Mac has adb and the TV allows it: it can start any app, which
    some TVs refuse to do over the remote protocol. Otherwise the remote protocol is tried.
    """
    from utility.tv_adb import AdbError, adb_path, open_app, play_peacock, play_youtube_tv
    packages_for(service)
    try:
        adb_path()
    except AdbError:
        return _launch_over_remote(host, service)
    try:
        if service == 'youtube_tv' and query:
            return play_youtube_tv(host, query, replay=replay)
        if service == 'peacock' and query:
            return play_peacock(host, query, replay=replay)
        return open_app(host, APPS[service])
    except AdbError as error:
        raise GoogleTVError(str(error)) from None


def _launch_over_remote(host, service):
    """Open ``service``'s app on the paired TV, trying each known package.

    Returns the package once the TV reports it in the foreground. Some TVs (TCL's Google TV builds among them)
    refuse remote app launches outright or hand links to their own browser; that is reported, never called opened.
    """
    _, CannotConnect, ConnectionClosed, InvalidAuth = _library()
    candidates = packages_for(service)

    async def send():
        remote = _remote(host, watch_apps=True)
        await remote.async_generate_cert_if_missing()  # A brand-new certificate is unpaired; connect says so.
        await remote.async_connect()
        try:
            for package in candidates:
                remote.send_launch_app_command(package)
                for _ in range(int(OPEN_WAIT / 0.25)):
                    await asyncio.sleep(0.25)
                    if remote.current_app == package:
                        return package
            return None
        finally:
            remote.disconnect()
    try:
        opened = _run(send(), timeout=TIMEOUT + OPEN_WAIT * len(candidates))
    except InvalidAuth:
        raise GoogleTVError('Pair Courtside with this TV first (Settings › Watch on your TV)') from None
    except (CannotConnect, ConnectionClosed, OSError):
        raise GoogleTVError(f'No Google TV answered at {host}') from None
    if not opened:
        raise GoogleTVError(f'The TV didn’t open {NAMES[service]}. Some TVs, including TCL Google TVs, '
                            'block other devices from opening apps.')
    return opened
