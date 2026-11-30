import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from utility import tv_app, tv_pivot
from utility.tv_adb import AdbError


class FakeTv:
    def __init__(self, installed=None, reversed_ports='', reachable=True):
        self.calls = []
        self.version = installed
        self.reversed = reversed_ports
        self.reachable = reachable

    def connect(self):
        if not self.reachable:
            raise AdbError('The TV didn’t answer over ADB. Is network debugging on?')
        self.calls.append(('connect',))

    def call(self, *args, **kwargs):
        self.calls.append(args)
        if args[:3] == ('shell', 'dumpsys', 'package'):
            return f'    versionCode={self.version}' if self.version else ''
        if args[0] == 'install':
            return 'Success'
        if args == ('reverse', '--list'):
            return self.reversed
        if args[:3] == ('shell', 'am', 'start'):
            return 'Starting: Intent { cmp=app.courtside.pivot/.CourtsideActivity }'
        return ''


class TvAppTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = patch.object(tv_app, 'STATE', Path(folder.name) / 'tv-app.json')
        patcher.start()
        self.addCleanup(patcher.stop)
        keeper = patch.object(tv_app, 'start_keeper')
        self.keeper = keeper.start()
        self.addCleanup(keeper.stop)
        site = patch.object(tv_app, 'static_site', return_value='https://someone.github.io/NCAA')
        site.start()
        self.addCleanup(site.stop)
        mac = patch.object(tv_app, 'mac_address', return_value='192.168.0.20')
        mac.start()
        self.addCleanup(mac.stop)

    def test_set_up_installs_tunnels_remembers_and_opens(self):
        tv = FakeTv()
        self.assertEqual(tv_app.set_up('192.168.0.75', 5123, tv=tv), {'host': '192.168.0.75', 'opened': True})
        self.assertTrue(any(call[0] == 'install' for call in tv.calls))
        # The TV always loads 127.0.0.1:4310, whatever port this Mac serves on.
        self.assertIn(('reverse', 'tcp:4310', 'tcp:5123'), tv.calls)
        # Opened with its fallback for when the Mac is off (the static site, which has no key), and the Mac's
        # address, so Watch with Pivot can say whether the Mac is off or just Courtside is closed.
        self.assertIn(('shell', 'am', 'start', '-n', 'app.courtside.pivot/.CourtsideActivity',
                       '--es', 'cloud', 'https://someone.github.io/NCAA', '--es', 'key', "''", '--es', 'mac', '192.168.0.20'), tv.calls)
        self.assertEqual(tv_app.remembered(), '192.168.0.75')
        self.keeper.assert_called_once_with(5123)

    def test_set_up_can_skip_opening(self):
        tv = FakeTv(installed=tv_pivot.APK_VERSION)
        tv_app.set_up('192.168.0.75', 4310, open_now=False, tv=tv)
        self.assertFalse(any(call[0] == 'install' for call in tv.calls))
        self.assertFalse(any(call[:3] == ('shell', 'am', 'start') for call in tv.calls))

    def test_only_home_network_tvs(self):
        with self.assertRaises(Exception):
            tv_app.set_up('8.8.8.8', 4310, tv=FakeTv())
        self.assertIsNone(tv_app.remembered())

    def test_keeper_leaves_a_live_tunnel_alone(self):
        tv_app.remember('192.168.0.75')
        tv = FakeTv(reversed_ports='192.168.0.75:5555 tcp:4310 tcp:4310\n')
        self.assertTrue(tv_app.keep_once(4310, make_tv=lambda host: tv))
        self.assertNotIn(('reverse', 'tcp:4310', 'tcp:4310'), tv.calls)

    def test_keeper_reopens_a_dropped_tunnel(self):
        tv_app.remember('192.168.0.75')
        tv = FakeTv()
        self.assertTrue(tv_app.keep_once(4310, make_tv=lambda host: tv))
        self.assertIn(('reverse', 'tcp:4310', 'tcp:4310'), tv.calls)

    def test_keeper_waits_out_a_sleeping_tv_and_does_nothing_once_forgotten(self):
        tv_app.remember('192.168.0.75')
        self.assertFalse(tv_app.keep_once(4310, make_tv=lambda host: FakeTv(reachable=False)))
        tv_app.forget()
        self.assertFalse(tv_app.keep_once(4310, make_tv=lambda host: self.fail('no TV to reach')))



class WatchWithPivotTests(unittest.TestCase):
    def setUp(self):
        tv_app._set_watch(state='idle')

    def test_plays_in_youtube_tv_then_shows_pivot(self):
        calls = []
        play = lambda host, query, replay: calls.append(('play', host, query, replay))
        pivot = lambda host, gameid, port: calls.append(('pivot', host, gameid, port)) or {'side_by_side': True}
        tv_app.run_watch('192.168.0.75', 'g1', 'Austin Peay vs Furman', True, '4310', play=play, pivot=pivot)
        self.assertEqual(calls, [('play', '192.168.0.75', 'Austin Peay vs Furman', True), ('pivot', '192.168.0.75', 'g1', '4310')])
        self.assertEqual(tv_app.watch_status()['state'], 'done')
        self.assertTrue(tv_app.watch_status()['side_by_side'])

    def test_a_failed_play_skips_pivot_and_says_why(self):
        def play(host, query, replay):
            raise AdbError('YouTube TV opened the search, but the game didn’t start')
        tv_app.run_watch('192.168.0.75', 'g1', 'A vs B', False, '4310', play=play, pivot=lambda *args: self.fail('no pivot'))
        self.assertEqual(tv_app.watch_status()['state'], 'error')
        self.assertIn('didn’t start', tv_app.watch_status()['error'])

    def test_start_needs_a_set_up_tv_and_one_at_a_time(self):
        with patch.object(tv_app, 'remembered', return_value=None), self.assertRaises(AdbError):
            tv_app.start_watch('g1', 'A vs B', False, '4310')
        started = []
        tv_app.start_watch('g1', 'A vs B', False, '4310', host='192.168.0.75', run=lambda *args: started.append(args))
        with self.assertRaises(AdbError):  # Still "playing": the first one hasn't finished.
            tv_app.start_watch('g2', 'C vs D', False, '4310', host='192.168.0.75', run=lambda *args: None)
        self.assertEqual(started[0][:4], ('192.168.0.75', 'g1', 'A vs B', False))



class ExitWatchTests(unittest.TestCase):
    def test_x_closes_pivot_and_youtube_tv_and_brings_courtside_back(self):
        tv = FakeTv()
        self.assertEqual(tv_app.exit_watch('192.168.0.75', tv=tv), {'host': '192.168.0.75', 'closed': True})
        self.assertEqual([call for call in tv.calls if call[:2] == ('shell', 'am')], [
            ('shell', 'am', 'stopservice', '-n', 'app.courtside.pivot/.OverlayService'),
            ('shell', 'am', 'force-stop', 'com.google.android.youtube.tvunplugged'),
            ('shell', 'am', 'start', '-n', 'app.courtside.pivot/.CourtsideActivity'),  # No page: it opens where it was.
        ])
        self.assertEqual(tv_app.watch_status()['state'], 'idle')


class PointTvTests(unittest.TestCase):
    def test_the_tv_gets_the_cloud_server_and_key(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'cloud.json'
            path.write_text('{"url": "https://courtside.example.org", "key": "court-1234"}')
            with patch.object(tv_app, 'CLOUD', path):
                tv = FakeTv(installed=tv_pivot.APK_VERSION)
                tv_app.point_tv('192.168.0.75', tv=tv)
        start = next(call for call in tv.calls if call[:3] == ('shell', 'am', 'start'))
        self.assertIn("https://courtside.example.org", start)
        self.assertIn("court-1234", start)

    def test_without_a_cloud_server_the_tv_gets_the_static_site(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(tv_app, 'CLOUD', Path(folder) / 'missing.json'), \
                patch.object(tv_app, 'static_site', return_value='https://someone.github.io/NCAA'):
            self.assertIsNone(tv_app.cloud_server())
            tv = FakeTv(installed=tv_pivot.APK_VERSION)
            tv_app.point_tv('192.168.0.75', tv=tv)
        start = next(call for call in tv.calls if call[:3] == ('shell', 'am', 'start'))
        self.assertIn('https://someone.github.io/NCAA', start)

    def test_nothing_to_point_at_without_either(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(tv_app, 'CLOUD', Path(folder) / 'missing.json'), \
                patch.object(tv_app, 'static_site', return_value=None):
            with self.assertRaises(AdbError):
                tv_app.point_tv('192.168.0.75', tv=FakeTv())

    def test_the_static_site_comes_from_the_github_remote(self):
        self.assertEqual(tv_app.static_site('https://github.com/smileytr25/NCAA.git'), 'https://smileytr25.github.io/NCAA')
        self.assertEqual(tv_app.static_site('git@github.com:SomeOne/My-Repo.git'), 'https://someone.github.io/My-Repo')
        self.assertIsNone(tv_app.static_site('https://gitlab.com/someone/repo'))


if __name__ == '__main__':
    unittest.main()
