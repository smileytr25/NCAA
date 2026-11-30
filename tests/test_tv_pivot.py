import unittest
from unittest.mock import patch

from utility import tv_pivot
from utility.tv_adb import AdbError


ACTIVITIES = """  * Task{4967489 #980 type=standard A=10106:com.google.android.youtube.tvunplugged U=0 visible=true mode=%s translucent=false sz=1}
        mBounds=Rect(%s)
    topResumedActivity=ActivityRecord{75a1e53 u0 com.google.android.youtube.tvunplugged/com.google.android.apps.youtube.tvunplugged.activity.MainActivity t980}
"""


class FakeTv:
    """Answers like the TCL Google TV: a 1920x1080 UI, YouTube TV in front, windows allowed when ``windows``."""

    def __init__(self, installed=None, install_out='Success', windows=True, home=False):
        self.calls = []
        self.version = installed
        self.install_out = install_out
        self.windows, self.home = windows, home
        self.mode, self.bounds = 'fullscreen', (0, 0, 1920, 1080)

    def sleep(self, seconds):
        pass

    def connect(self):
        self.calls.append(('connect',))

    def call(self, *args, **kwargs):
        self.calls.append(args)
        if args[:3] == ('shell', 'dumpsys', 'package'):
            return f'    versionCode={self.version} minSdk=26' if self.version else ''
        if args[0] == 'install':
            out, self.install_out = self.install_out, 'Success'
            return out
        if args[:4] == ('shell', 'dumpsys', 'activity', 'services'):
            return '  * ServiceRecord{9ca1982 u0 app.courtside.pivot/.OverlayService}'
        if args[:4] == ('shell', 'dumpsys', 'activity', 'activities'):
            if self.home:
                return 'topResumedActivity=ActivityRecord{1 u0 com.google.android.apps.tv.launcherx/.MainActivity t2}'
            return ACTIVITIES % (self.mode, '%d, %d - %d, %d' % self.bounds)
        if args[:4] == ('shell', 'settings', 'get', 'secure'):
            return 'com.example/.Other\n'
        if args[:2] == ('shell', 'wm'):
            return 'Physical size: 3840x2160\nOverride size: 1920x1080'
        if args[:3] == ('shell', 'am', 'start') and self.windows:
            self.mode = 'freeform'
        if args[:4] == ('shell', 'am', 'task', 'resize') and self.mode == 'freeform':
            self.bounds = tuple(int(value) for value in args[5:9])
        return 'Starting service'


class TvPivotTests(unittest.TestCase):
    def test_the_remote_switch_is_written_off_and_on_until_android_runs_it(self):
        tv = FakeTv()
        self.assertFalse(tv_pivot.enable_remote_switch(tv))  # FakeTv never reports it running.
        writes = [call[-1] for call in tv.calls if call[:4] == ('shell', 'settings', 'put', 'secure') and call[4] == 'enabled_accessibility_services']
        self.assertEqual(writes[:2], ['com.example/.Other', 'com.example/.Other:' + tv_pivot.REMOTE_SWITCH])
        self.assertEqual(len(writes), 6)

    def test_show_installs_tunnels_and_starts_the_overlay(self):
        tv = FakeTv()
        tv_pivot.show('192.168.0.75', '2026-11-28-Elon-vs-NC State-m', 4310, tv=tv)
        self.assertIn(('shell', 'appops', 'set', tv_pivot.PACKAGE, 'SYSTEM_ALERT_WINDOW', 'allow'), tv.calls)
        self.assertIn(('reverse', 'tcp:4310', 'tcp:4310'), tv.calls)
        # The remote switch (hold Back) is turned on, keeping the TV's other accessibility services.
        self.assertIn(('shell', 'settings', 'put', 'secure', 'enabled_accessibility_services',
                       'com.example/.Other:app.courtside.pivot/app.courtside.pivot.RemoteSwitch'), tv.calls)
        self.assertTrue(any(call[0] == 'install' for call in tv.calls))
        start = next(call for call in tv.calls if 'start-foreground-service' in call)
        url = start[start.index('url') + 1]
        # Quoted for the TV's shell, where & would end the command.
        self.assertEqual(url, "'http://127.0.0.1:4310/pivot/2026-11-28-Elon-vs-NC%20State-m?tv=1&split=0.32&side=right'")
        self.assertEqual(start[start.index('width') + 1], '1.00')  # The page frames the whole screen.

    def test_current_install_is_left_alone(self):
        tv = FakeTv(installed=tv_pivot.APK_VERSION)
        tv_pivot.show('192.168.0.75', "2026-11-28-St. John's-vs-Iona-m", 4310, side='left', tv=tv)
        self.assertFalse(any(call[0] == 'install' for call in tv.calls))
        start = next(call for call in tv.calls if 'start-foreground-service' in call)
        self.assertIn("St.%20John%27s", start[start.index('url') + 1])
        self.assertEqual(start[start.index('side') + 1], 'left')
        self.assertEqual(tv.bounds, (614, 172, 1920, 907))  # The video moves right of a left-hand panel.

    def test_video_moves_beside_the_panel(self):
        tv = FakeTv()
        self.assertEqual(tv_pivot.show('192.168.0.75', 'g', 4310, tv=tv), {'side_by_side': True})
        self.assertIn(('shell', 'am', 'start', '--windowingMode', '5', '-n',
                       'com.google.android.youtube.tvunplugged/com.google.android.apps.youtube.tvunplugged.activity.MainActivity'), tv.calls)
        self.assertEqual(tv.bounds, (0, 172, 1306, 907))
        self.assertIn(('shell', 'settings', 'put', 'global', 'enable_freeform_support', '1'), tv.calls)
        tv_pivot.hide('192.168.0.75', tv=tv)
        self.assertEqual(tv.bounds, (0, 0, 1920, 1080))

    def test_without_windows_the_panel_covers_one_side(self):
        tv = FakeTv(windows=False)
        self.assertEqual(tv_pivot.show('192.168.0.75', 'g', 4310, tv=tv), {'side_by_side': False})
        start = next(call for call in tv.calls if 'start-foreground-service' in call)
        self.assertNotIn('split', start[start.index('url') + 1])
        self.assertEqual(start[start.index('width') + 1], '0.32')
        self.assertFalse(tv_pivot.place_video(FakeTv(home=True), 0.32))  # Nothing to move on the home screen.

    def test_video_bounds_keep_16_by_9(self):
        self.assertEqual(tv_pivot.video_bounds((1920, 1080), 0.32), (0, 172, 1306, 907))
        self.assertEqual(tv_pivot.video_bounds((1920, 1080), 0.25, 'left'), (480, 135, 1920, 945))

    def test_an_incompatible_install_is_replaced(self):
        tv = FakeTv(installed=0, install_out='Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE: signatures do not match]')
        tv_pivot.ensure_installed(tv)
        self.assertIn(('uninstall', tv_pivot.PACKAGE), tv.calls)

    def test_bad_game_ids_are_refused(self):
        for gameid in ('', '../api', 'a/b', None):
            with self.assertRaises(AdbError):
                tv_pivot.show('192.168.0.75', gameid, 4310, tv=FakeTv())

    def test_hide_and_showing(self):
        tv = FakeTv()
        tv_pivot.hide('192.168.0.75', tv=tv)
        self.assertIn(('shell', 'am', 'stopservice', '-n', tv_pivot.SERVICE), tv.calls)
        self.assertTrue(tv_pivot.showing('192.168.0.75', tv=FakeTv()))

    def test_sync_is_shared_with_the_server_clock(self):
        tv_pivot.put_sync('game-1', {'mode': 'live', 'offset': 45000, 'paused': False})
        with patch('utility.tv_pivot.time.time', return_value=1000.0):
            shared = tv_pivot.get_sync('game-1')
        self.assertEqual(shared['sync']['offset'], 45000)
        self.assertEqual(shared['now'], 1_000_000)
        self.assertIsNone(tv_pivot.get_sync('game-2')['sync'])


class TvPivotApiTests(unittest.TestCase):
    def setUp(self):
        from flask import Flask
        from utility import desktop_api
        app = Flask(__name__)
        app.register_blueprint(desktop_api.blueprint)
        self.client = app.test_client()

    def test_sync_round_trip_and_limits(self):
        sync = {'mode': 'replay', 'paused': True, 'at': 1795890971000}
        self.assertEqual(self.client.put('/api/pivot/sync/g%20one', json={'sync': sync}).status_code, 200)
        self.assertEqual(self.client.get('/api/pivot/sync/g%20one').get_json()['sync'], sync)
        self.assertEqual(self.client.put('/api/pivot/sync/g', json={'sync': 'nope'}).status_code, 400)
        self.assertEqual(self.client.put('/api/pivot/sync/g', json={'sync': {'x': 'y' * 5000}}).status_code, 400)

    def test_show_errors_come_back_as_400(self):
        with patch('utility.tv_pivot.show', side_effect=AdbError('Is network debugging on?')):
            response = self.client.post('/api/tv/pivot', json={'host': '192.168.0.75', 'gameid': 'g', 'show': True})
        self.assertEqual(response.status_code, 400)
        self.assertIn('network debugging', response.get_json()['error'])


if __name__ == '__main__':
    unittest.main()
