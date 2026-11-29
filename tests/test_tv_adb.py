import unittest
from unittest.mock import MagicMock, patch

from PIL import Image

from utility import tv_adb
from utility.tv_adb import AdbError, play_youtube_tv, search_query, youtube_tv_state

RED, WHITE, DARK = (255, 0, 51), (241, 241, 241), (15, 15, 15)


def screen(**pixels):
    image = Image.new('RGB', (1280, 720), DARK)
    spots = dict(picker=(610, 113), menu=(80, 141), ring=(1088, 141), scrolled=(80, 56), panel=(1200, 147))
    for name, color in pixels.items():
        image.putpixel(spots[name], color)
    return image


class FakeTv:
    """Plays back screens in response to keys; records what was pressed and typed."""
    def __init__(self, picker=True, playing_after=1):
        self.state = 'picker' if picker else 'menu'
        self.rights, self.keys, self.typed, self.polls, self.playing_after = 0, [], '', 0, playing_after
        self.started = []

    connect = sleep = lambda self, *a: None

    def installed(self, packages):
        return packages[0]

    def start(self, package, cold=False):
        self.started.append((package, cold))

    def key(self, name, pause=None):
        self.keys.append(name)
        if self.state == 'picker' and name == 'DPAD_CENTER':
            self.state = 'menu'
        elif self.state == 'menu' and name == 'DPAD_RIGHT':
            self.rights += 1
            if self.rights == 3:
                self.state = 'search_focused'
        elif self.state == 'search_focused' and name == 'DPAD_DOWN':
            self.state = 'search_keyboard'
        elif self.state == 'search_keyboard' and name == 'DPAD_CENTER':
            self.state = 'join_prompt'
        elif self.state == 'join_prompt' and name == 'DPAD_CENTER':
            self.state = 'video'

    def type(self, text):
        self.typed += text

    def screen(self):
        return dict(picker=screen(picker=RED), menu=screen(menu=RED), search_focused=screen(menu=RED, ring=WHITE),
                    search_keyboard=screen(scrolled=RED), join_prompt=screen(panel=WHITE)).get(self.state, screen())

    def playing(self, package):
        self.polls += 1
        return self.state == 'video' and self.polls >= self.playing_after

    def session_state(self, package):
        if self.state != 'video':
            return None
        return 'PLAYING' if self.playing(package) else 'BUFFERING'


class TvAdbTests(unittest.TestCase):
    def test_screens_are_told_apart(self):
        self.assertEqual(youtube_tv_state(screen(picker=RED)), 'picker')
        self.assertEqual(youtube_tv_state(screen(menu=RED)), 'menu')
        self.assertEqual(youtube_tv_state(screen(menu=RED, ring=WHITE)), 'search_focused')
        self.assertEqual(youtube_tv_state(screen(scrolled=RED)), 'search_keyboard')
        self.assertEqual(youtube_tv_state(screen(panel=WHITE)), 'join_prompt')
        self.assertEqual(youtube_tv_state(screen()), 'unknown')
        self.assertEqual(youtube_tv_state(None), 'unknown')

    def test_search_text_fits_the_on_screen_keyboard(self):
        self.assertEqual(search_query('Baylor vs Gonzaga'), 'baylor gonzaga')
        self.assertEqual(search_query("Texas A&M vs St. John's (NY)"), 'texas am st johns')

    def test_route_with_and_without_the_profile_picker(self):
        for picker in (True, False):
            tv = FakeTv(picker=picker)
            self.assertEqual(play_youtube_tv('192.168.0.75', 'Baylor vs Gonzaga', tv=tv), 'YouTube TV')
            self.assertEqual(tv.started, [(tv_adb.YOUTUBE_TV, True)])  # Always a cold start.
            self.assertEqual(tv.typed, 'baylor gonzaga')
            self.assertEqual(tv.keys.count('DPAD_CENTER'), 3 if picker else 2)

    def test_a_replay_starts_from_the_beginning(self):
        tv = FakeTv(picker=False)
        play_youtube_tv('192.168.0.75', 'Baylor vs Gonzaga', replay=True, tv=tv)
        self.assertEqual(tv.keys[-2:], ['DPAD_DOWN', 'DPAD_CENTER'])
        live = FakeTv(picker=False)
        play_youtube_tv('192.168.0.75', 'Baylor vs Gonzaga', tv=live)
        self.assertEqual(live.keys[-2:], ['DPAD_CENTER', 'DPAD_CENTER'])

    def test_an_ok_that_lands_before_the_results_settle_is_pressed_again(self):
        tv = FakeTv(picker=False)
        dropped = []
        press = tv.key
        def key(name, pause=None):
            if name == 'DPAD_CENTER' and tv.state == 'search_keyboard' and not dropped:
                dropped.append(name)  # The first OK on the results does nothing.
                tv.keys.append(name)
                return
            press(name, pause)
        tv.key = key
        self.assertEqual(play_youtube_tv('192.168.0.75', 'Baylor vs Gonzaga', replay=True, tv=tv), 'YouTube TV')
        self.assertEqual(tv.keys[-2:], ['DPAD_DOWN', 'DPAD_CENTER'])  # Then the prompt, from the beginning.

    def test_route_stops_with_a_reason_when_search_never_appears(self):
        tv = FakeTv(picker=False)
        tv.key = lambda name, pause=None: tv.keys.append(name)  # Presses do nothing.
        with self.assertRaisesRegex(AdbError, 'search button'):
            play_youtube_tv('192.168.0.75', 'Baylor vs Gonzaga', tv=tv)

    def test_unauthorized_tv_asks_to_allow_this_mac(self):
        run = MagicMock(side_effect=[MagicMock(), MagicMock(stdout=b'', stderr=b'error: device unauthorized', returncode=1)])
        with patch.object(tv_adb, 'adb_path', return_value='/opt/homebrew/bin/adb'):
            tv = tv_adb.Tv('192.168.0.75', run=run)
        with self.assertRaisesRegex(AdbError, 'Allow this Mac'):
            tv.connect()


if __name__ == '__main__':
    unittest.main()


YELLOW = (250, 200, 20)


def peacock_screen(state):
    image = Image.new('RGB', (1280, 720), DARK)
    boxes = dict(details=(100, 635, 600, 665), search=(110, 126, 196, 154), menu=(40, 222, 280, 272),
                 home=(100, 420, 280, 515), picker=(60, 48, 98, 72))
    if state in boxes:
        x0, y0, x1, y1 = boxes[state]
        color = (255, 255, 255) if state == 'picker' else YELLOW
        for x in range(x0, x1):
            for y in range(y0, y1):
                image.putpixel((x, y), color)
    return image


class FakePeacock:
    def __init__(self, picker):
        self.state, self.keys, self.typed, self.started = ('picker' if picker else 'home'), [], '', []
        self.downs = 0

    connect = sleep = lambda self, *a: None

    def installed(self, packages):
        return packages[0]

    def start(self, package, cold=False):
        self.started.append((package, cold))

    def key(self, name, pause=None):
        self.keys.append(name)
        moves = {('picker', 'DPAD_CENTER'): 'home', ('home', 'DPAD_LEFT'): 'menu', ('menu', 'DPAD_CENTER'): 'search',
                 ('details', 'DPAD_CENTER'): 'video'}
        if self.state == 'search' and name == 'DPAD_DOWN':
            self.downs += 1
        elif self.state == 'search' and name == 'DPAD_CENTER' and self.downs == 4:
            self.state = 'details'
            return
        self.state = moves.get((self.state, name), self.state)

    def type(self, text):
        self.typed += text

    def screen(self):
        return peacock_screen(self.state)

    def playing(self, package):
        return self.state == 'video'


class PeacockRouteTests(unittest.TestCase):
    def test_screens_are_told_apart(self):
        for state in ('details', 'search', 'menu', 'home', 'picker'):
            self.assertEqual(tv_adb.peacock_state(peacock_screen(state)), state)
        self.assertEqual(tv_adb.peacock_state(peacock_screen('video')), 'unknown')

    def test_route_with_and_without_the_profile_picker(self):
        for picker in (True, False):
            tv = FakePeacock(picker)
            self.assertEqual(tv_adb.play_peacock('192.168.0.75', 'Vanderbilt vs Ohio State', replay=True, tv=tv), 'Peacock')
            self.assertEqual(tv.started, [(tv_adb.PEACOCK, True)])
            self.assertEqual(tv.typed, 'vanderbilt ohio state')
            self.assertEqual(tv.downs, 4)
