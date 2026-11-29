"""Drive a Google TV over ADB (network debugging): open a streaming app, and for YouTube TV search for the
game and start it.

Some Google TVs (TCL's among them) refuse every "open app" request from the Android TV Remote protocol and
hand web links to their own browser, but ADB can start any installed app. The YouTube TV app draws its own
interface (the UI dump is empty), so each step is confirmed from a screenshot by sampling a few pixels,
calibrated on a TCL Google TV at 1280x720:

* profile picker   - the red YouTube TV logo centered at the top
* main menu        - the red logo at the top left of the tab bar
* search focused   - the menu logo, and the search button turned white
* search keyboard  - the logo moved up (the page scrolls once the keyboard has focus)
* "Join live?"     - the white first option of the right-hand panel, with no menu logo
* playing          - Android's media session for the app reports PLAYING

YouTube TV is force-stopped first so it always starts cold: whatever the session cache held (a video
playing, an old search), the route begins at the profile picker or the menu. The TV must have network
debugging on and have allowed this Mac once.
"""
import io
import re
import shutil
import subprocess
import time

from utility.roku import safe_host

YOUTUBE_TV = 'com.google.android.youtube.tvunplugged'
PEACOCK = 'com.peacocktv.peacockandroid'
ADB_CANDIDATES = ('/opt/homebrew/bin/adb', '/usr/local/bin/adb')
KEY_PAUSE = 0.8
TYPE_PAUSE = 0.25


class AdbError(Exception):
    pass


def adb_path():
    found = shutil.which('adb') or next((path for path in ADB_CANDIDATES if shutil.os.path.exists(path)), None)
    if not found:
        raise AdbError('adb isn’t installed on this Mac (brew install --cask android-platform-tools)')
    return found


class Tv:
    """One TV over ADB."""

    def __init__(self, host, run=subprocess.run, sleep=time.sleep):
        self.serial = f'{safe_host(host)}:5555'
        self._run, self.sleep = run, sleep
        self.adb = adb_path()

    def call(self, *args, binary=False, timeout=20):
        try:
            result = self._run([self.adb, '-s', self.serial, *args], capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise AdbError('The TV stopped answering over ADB') from None
        return result.stdout if binary else result.stdout.decode(errors='replace')

    def connect(self):
        try:
            self._run([self.adb, 'connect', self.serial], capture_output=True, timeout=10)
            state = self._run([self.adb, '-s', self.serial, 'get-state'], capture_output=True, timeout=10)
        except subprocess.TimeoutExpired:
            raise AdbError('The TV didn’t answer over ADB. Is network debugging on?') from None
        text = (state.stdout + state.stderr).decode(errors='replace')
        if 'unauthorized' in text:
            raise AdbError('Allow this Mac on the TV: accept the “Allow USB debugging?” prompt')
        if state.returncode != 0 or 'device' not in text:
            raise AdbError('The TV didn’t answer over ADB. Is network debugging on?')

    def key(self, name, pause=KEY_PAUSE):
        self.call('shell', 'input', 'keyevent', f'KEYCODE_{name}')
        self.sleep(pause)

    def type(self, text):
        for char in text:
            self.call('shell', 'input', 'text', '%s' if char == ' ' else char)
            self.sleep(TYPE_PAUSE)

    def installed(self, packages):
        listed = set(re.findall(r'package:(\S+)', self.call('shell', 'pm', 'list', 'packages')))
        return next((package for package in packages if package in listed), None)

    def start(self, package, cold=False):
        if cold:
            self.call('shell', 'am', 'force-stop', package)
            self.sleep(1)
        self.call('shell', 'monkey', '-p', package, '-c', 'android.intent.category.LEANBACK_LAUNCHER', '1')

    def screen(self):
        from PIL import Image
        data = self.call('exec-out', 'screencap', '-p', binary=True, timeout=15)
        try:
            return Image.open(io.BytesIO(data)).convert('RGB').resize((1280, 720))
        except Exception:  # noqa: BLE001 - a bad capture reads as "unknown"
            return None

    def session_state(self, package):
        """``package``'s media-session state ("PLAYING", "BUFFERING", "PAUSED", ...), or None without a player."""
        sessions = self.call('shell', 'dumpsys', 'media_session')
        block = sessions.split(f'package={package}', 1)
        if len(block) != 2:
            return None
        found = re.search(r'state=PlaybackState \{state=([A-Z_]+)', block[1].split('package=', 1)[0])
        return found.group(1) if found else None

    def playing(self, package):
        return self.session_state(package) == 'PLAYING'


def _red(pixel):
    return pixel[0] > 200 and pixel[1] < 60 and pixel[2] < 90


def _white(pixel):
    return min(pixel) > 220


def youtube_tv_state(image):
    """Which YouTube TV screen a 1280x720 screenshot shows."""
    if image is None:
        return 'unknown'
    at = image.getpixel
    if _red(at((610, 113))):
        return 'picker'
    if _red(at((80, 141))):
        return 'search_focused' if _white(at((1088, 141))) else 'menu'
    if _red(at((80, 56))):
        return 'search_keyboard'
    if _white(at((1200, 147))):
        return 'join_prompt'
    return 'unknown'


def search_query(text):
    """What to type: lower-case letters, digits and single spaces (the on-screen keyboard's own set)."""
    text = re.sub(r'\([^)]*\)', ' ', str(text or '').lower())  # "St. John's (NY)" -> "st johns"
    words = re.sub(r'[^a-z0-9 ]+', ' ', re.sub(r"[&'.’]", '', text)).split()
    return ' '.join(word for word in words if word != 'vs')[:60]


def _wait(tv, wanted, seconds):
    end = time.monotonic() + seconds
    state = 'unknown'
    while time.monotonic() < end:
        state = youtube_tv_state(tv.screen())
        if state in wanted:
            return state
        tv.sleep(1)
    return state


def play_youtube_tv(host, query, replay=False, tv=None, log=lambda message: None):
    """Open YouTube TV, search for ``query`` and start the first result; returns once it is playing.

    A live game joins live (the prompt's first choice); a replay starts from the beginning (one down).
    """
    tv = tv or Tv(host)
    query = search_query(query)
    if not query:
        raise AdbError('No game to search for')
    tv.connect()
    if not tv.installed([YOUTUBE_TV]):
        raise AdbError('YouTube TV isn’t installed on the TV')
    tv.start(YOUTUBE_TV, cold=True)
    state = _wait(tv, {'picker', 'menu', 'search_focused'}, 25)
    log(f'opened: {state}')
    if state == 'picker':
        tv.key('DPAD_CENTER', pause=2)
        state = _wait(tv, {'menu', 'search_focused'}, 15)
    if state not in ('menu', 'search_focused'):
        raise AdbError('YouTube TV didn’t reach its menu (is the profile picker asking for someone else?)')
    for _ in range(6):  # Home, Live, the store, then search: one step at a time, checked each time.
        if state == 'search_focused':
            break
        tv.key('DPAD_RIGHT', pause=1.2)
        state = youtube_tv_state(tv.screen())
    if state != 'search_focused':
        raise AdbError('Couldn’t find YouTube TV’s search button')
    tv.key('DPAD_DOWN', pause=1.2)
    if _wait(tv, {'search_keyboard'}, 6) != 'search_keyboard':
        raise AdbError('YouTube TV’s search keyboard didn’t open')
    tv.type(query)  # A cold start always has an empty search box.
    log(f'typed: {query}')
    tv.sleep(3.5)
    for _ in range(3):  # Microphone -> space -> delete -> the first result.
        tv.key('DPAD_RIGHT')
    tv.key('DPAD_CENTER', pause=3)
    if _wait(tv, {'join_prompt'}, 5) == 'join_prompt':
        if replay:
            tv.key('DPAD_DOWN')  # "Play from beginning" is the second choice for a recording.
        tv.key('DPAD_CENTER', pause=2)  # A live game's first choice is "Join live".
    # A recording takes longer to start than joining live (measured: over 20 seconds for a game from that day).
    # If OK landed while the results were still settling, nothing opens and there's no player at all: press it
    # again (twice at most). Never once a player exists, where OK would pause the game.
    retries = 2
    for second in range(45 if replay else 20):
        state = tv.session_state(YOUTUBE_TV)
        if state == 'PLAYING':
            return 'YouTube TV'
        if state is None and retries and second and second % 8 == 0:
            retries -= 1
            tv.key('DPAD_CENTER', pause=3)
            if youtube_tv_state(tv.screen()) == 'join_prompt':
                if replay:
                    tv.key('DPAD_DOWN')
                tv.key('DPAD_CENTER', pause=2)
        tv.sleep(1)
    raise AdbError('YouTube TV opened the search, but the game didn’t start')


def _count(image, box, test):
    x0, y0, x1, y1 = box
    return sum(1 for x in range(x0, x1, 2) for y in range(y0, y1, 2) if test(image.getpixel((x, y))))


def _yellow(pixel):
    return pixel[0] > 220 and pixel[1] > 170 and pixel[2] < 90


def peacock_state(image):
    """Which Peacock screen a 1280x720 screenshot shows. Peacock marks focus in yellow."""
    if image is None:
        return 'unknown'
    if _count(image, (100, 635, 600, 665), _yellow) > 300:
        return 'details'        # The game's page, its Watch button focused.
    if _count(image, (110, 126, 196, 154), _yellow) > 300:
        return 'search'         # Search page, the keyboard's Q focused.
    if _count(image, (40, 222, 280, 272), _yellow) > 100:
        return 'menu'           # Side menu open, Home outlined.
    if _count(image, (100, 420, 280, 515), _yellow) > 300:
        return 'home'           # Home, a banner button focused.
    if _count(image, (60, 48, 98, 72), _white) > 30:
        return 'picker'         # "Who's watching?"
    return 'unknown'


def _wait_for(tv, classify, wanted, seconds):
    end = time.monotonic() + seconds
    state = 'unknown'
    while time.monotonic() < end:
        state = classify(tv.screen())
        if state in wanted:
            return state
        tv.sleep(1)
    return state


def play_peacock(host, query, replay=False, tv=None, log=lambda message: None):
    """Open Peacock, search for ``query`` and start the first result; returns once it is playing.

    Route (TCL Google TV, 2026): profile picker if shown -> Home -> two rows down and Left to open the side
    menu (Left on the banner only turns the banner) -> Up to Search -> type -> four down to the first result ->
    its page opens with Watch focused ("Watch replay" for a replay). ``replay`` is accepted for symmetry with
    YouTube TV; Peacock's page focuses the right button either way.
    """
    tv = tv or Tv(host)
    query = search_query(query)
    if not query:
        raise AdbError('No game to search for')
    tv.connect()
    if not tv.installed([PEACOCK]):
        raise AdbError('Peacock isn’t installed on the TV')
    tv.start(PEACOCK, cold=True)
    state = _wait_for(tv, peacock_state, {'picker', 'home'}, 35)
    log(f'opened: {state}')
    if state == 'picker':
        tv.key('DPAD_CENTER', pause=3)
        state = _wait_for(tv, peacock_state, {'home'}, 20)
    if state != 'home':
        raise AdbError('Peacock didn’t reach its home screen')
    tv.key('DPAD_DOWN', pause=1)
    tv.key('DPAD_DOWN', pause=1)
    tv.key('DPAD_LEFT', pause=1.2)
    if _wait_for(tv, peacock_state, {'menu'}, 4) != 'menu':
        raise AdbError('Couldn’t open Peacock’s menu')
    tv.key('DPAD_UP')
    tv.key('DPAD_CENTER', pause=2)
    if _wait_for(tv, peacock_state, {'search'}, 6) != 'search':
        raise AdbError('Peacock’s search didn’t open')
    tv.type(query)
    log(f'typed: {query}')
    tv.sleep(3.5)
    for _ in range(4):  # Keyboard rows (3), the Results tab, then the first result.
        tv.key('DPAD_DOWN')
    tv.key('DPAD_CENTER', pause=3)
    if _wait_for(tv, peacock_state, {'details'}, 8) != 'details':
        raise AdbError('Peacock found no game for that search')
    tv.key('DPAD_CENTER', pause=3)
    end = time.monotonic() + 25
    while time.monotonic() < end:
        if tv.playing(PEACOCK):  # Peacock reports PLAYING during its pre-roll ad too.
            return 'Peacock'
        tv.sleep(1)
    raise AdbError('Peacock opened the game, but it didn’t start')


def open_app(host, packages, tv=None):
    """Start the first installed package of ``packages``; returns it."""
    tv = tv or Tv(host)
    tv.connect()
    package = tv.installed(packages)
    if not package:
        raise AdbError('That app isn’t installed on the TV')
    tv.start(package)
    return package
