"""Pivot on a Google TV: a panel floated beside the game, synced to where you are in it.

The TV runs a tiny overlay app (``tv/``, installed from ``tv/pivot-overlay.apk`` the first time) that draws a WebView
over whatever is playing and never takes focus, so the remote keeps driving YouTube TV. It loads Courtside through an
ADB reverse tunnel (the TV's own ``127.0.0.1:<port>`` reaches this Mac's server), so the server stays bound to this Mac
and nothing is opened on the network.

Side by side: with Android's freeform windows on (developer settings, read only at boot, so the TV restarts once),
the app you're watching is moved into a 16:9 window beside the panel instead of under it. The overlay then covers the
whole screen: the panel on one side, black bars above and below the video (the newest comment in the lower one), and
a clear hole the video shows through. Hiding Pivot gives the app the full screen back.

Sync: the Mac's Pivot panel stores its sync state here (``put_sync``) every time you change it, and the TV's page reads
it (``get_sync``) with the server's clock, so a basket tap or nudge on the Mac moves the TV too.
"""
import re
import shlex
import threading
from urllib.parse import quote
import time
from pathlib import Path

from utility.tv_adb import AdbError, Tv

PACKAGE = 'app.courtside.pivot'
SERVICE = f'{PACKAGE}/.OverlayService'
APK = Path(__file__).resolve().parents[1] / 'tv' / 'pivot-overlay.apk'
APK_VERSION = 6  # android:versionCode in tv/AndroidManifest.xml
SIDES = ('right', 'left')
GAME_ID = re.compile(r'^[^/\\\x00-\x1f]{1,120}$')  # e.g. "2026-11-28-Elon-vs-NC State-m"

_syncs = {}
_lock = threading.Lock()


def installed_version(tv):
    found = re.search(r'versionCode=(\d+)', tv.call('shell', 'dumpsys', 'package', PACKAGE))
    return int(found.group(1)) if found else None


def ensure_installed(tv):
    """Install (or update) the overlay app and let it draw over other apps."""
    if installed_version(tv) != APK_VERSION:
        if not APK.exists():
            raise AdbError('The TV overlay isn’t built (run tv/build.sh)')
        out = tv.call('install', '-r', str(APK), timeout=90)
        if 'INSTALL_FAILED_UPDATE_INCOMPATIBLE' in out:  # Signed by another build of the overlay.
            tv.call('uninstall', PACKAGE, timeout=30)
            out = tv.call('install', str(APK), timeout=90)
        if 'Success' not in out:
            raise AdbError(f'The TV wouldn’t install the Pivot overlay: {out.strip()[-160:]}')
    tv.call('shell', 'appops', 'set', PACKAGE, 'SYSTEM_ALERT_WINDOW', 'allow')


def page_url(port, gameid, split=None, side='right'):
    # Encoded whole: the ID has spaces and apostrophes. ``show`` also quotes it, since ``am`` gets it through a shell
    # (where ``&`` would end the command).
    url = f'http://127.0.0.1:{int(port)}/pivot/{quote(str(gameid), safe="")}?tv=1'
    return url + (f'&split={split:.2f}&side={side}' if split else '')


def display_size(tv):
    """The size apps are laid out at (the override, when the TV renders its UI below the panel's resolution)."""
    out = tv.call('shell', 'wm', 'size')
    found = re.search(r'Override size: (\d+)x(\d+)', out) or re.search(r'Physical size: (\d+)x(\d+)', out)
    return (int(found.group(1)), int(found.group(2))) if found else (1920, 1080)


def video_bounds(size, split, side='right'):
    """The largest 16:9 window beside a panel ``split`` of the screen wide, centered vertically."""
    width, height = size
    video_w = round(width * (1 - split))
    video_h = min(height, round(video_w * 9 / 16))
    top = (height - video_h) // 2
    left = 0 if side == 'right' else width - video_w
    return left, top, left + video_w, top + video_h


def watching_task(tv):
    """``(task id, component, windowing mode)`` of the app in front, unless that's the home screen."""
    out = tv.call('shell', 'dumpsys', 'activity', 'activities')
    found = re.search(r'topResumedActivity=ActivityRecord\{\S+ u0 (\S+)/(\S+) t(\d+)\}', out)
    if not found or 'launcher' in found.group(1) or found.group(1) in (PACKAGE, 'com.google.android.tvlauncher'):
        return None
    package, activity, task = found.groups()
    component = f'{package}/{activity}'
    mode = re.search(rf'Task\{{\S+ #{task} .*? mode=(\w+)', out)
    return task, component, mode.group(1) if mode else 'fullscreen'


def task_bounds(tv, task):
    out = tv.call('shell', 'dumpsys', 'activity', 'activities')
    block = out.split(f' #{task} ', 1)
    found = re.search(r'mBounds=Rect\((\d+), (\d+) - (\d+), (\d+)\)', block[1]) if len(block) == 2 else None
    return tuple(int(value) for value in found.groups()) if found else None


def enable_windows(tv):
    """Turn on freeform windows (takes effect after the TV's next restart)."""
    tv.call('shell', 'settings', 'put', 'global', 'enable_freeform_support', '1')
    tv.call('shell', 'settings', 'put', 'global', 'force_resizable_activities', '1')


def place_video(tv, split, side='right'):
    """Move the app you're watching into a window beside the panel; True when the TV allowed it."""
    found = watching_task(tv)
    if not found:
        return False
    task, component, mode = found
    if mode != 'freeform':  # Re-delivering its launch intent moves the running app into a window, without restarting it.
        tv.call('shell', 'am', 'start', '--windowingMode', '5', '-n', component)
        tv.sleep(1)
    bounds = video_bounds(display_size(tv), split, side)
    tv.call('shell', 'am', 'task', 'resize', task, *map(str, bounds))
    return task_bounds(tv, task) == bounds


def restore_video(tv):
    found = watching_task(tv)
    if found and found[2] == 'freeform':
        width, height = display_size(tv)
        tv.call('shell', 'am', 'task', 'resize', found[0], '0', '0', str(width), str(height))


def show(host, gameid, port, side='right', width=0.32, tv=None):
    """Slide Pivot out on the TV for ``gameid``; returns ``{'side_by_side': bool}``.

    Side by side when the TV allows windows (the video moves beside the panel); otherwise the panel covers that
    side of the video, and freeform windows are switched on for after the TV's next restart.
    """
    if not GAME_ID.match(str(gameid or '')):
        raise AdbError('No game to show')
    side = side if side in SIDES else 'right'
    width = min(max(float(width), 0.2), 0.5)
    tv = tv or Tv(host)
    tv.connect()
    ensure_installed(tv)
    tv.call('reverse', f'tcp:{int(port)}', f'tcp:{int(port)}')
    enable_windows(tv)
    beside = place_video(tv, width, side)
    out = tv.call('shell', 'am', 'start-foreground-service', '-n', SERVICE, '-a', 'show',
                  '--es', 'url', shlex.quote(page_url(port, gameid, width if beside else None, side)), '--es', 'side', side,
                  '--ef', 'width', f'{1.0 if beside else width:.2f}')
    if 'Error' in out:
        raise AdbError(f'The TV didn’t start the Pivot overlay: {out.strip()[-160:]}')
    return dict(side_by_side=beside)


def hide(host, tv=None):
    tv = tv or Tv(host)
    tv.connect()
    tv.call('shell', 'am', 'stopservice', '-n', SERVICE)
    restore_video(tv)


def showing(host, tv=None):
    tv = tv or Tv(host)
    tv.connect()
    return 'ServiceRecord' in tv.call('shell', 'dumpsys', 'activity', 'services', PACKAGE)


def put_sync(gameid, sync):
    with _lock:
        _syncs[str(gameid)] = dict(sync=sync, saved=time.time() * 1000)
        for key in [key for key, value in _syncs.items() if time.time() * 1000 - value['saved'] > 12 * 3600 * 1000]:
            del _syncs[key]


def get_sync(gameid):
    with _lock:
        found = _syncs.get(str(gameid))
    return dict(sync=found['sync'] if found else None, now=time.time() * 1000)
