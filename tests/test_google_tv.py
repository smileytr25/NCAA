import sys
import types
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from utility import google_tv
from utility.tv_adb import AdbError
from utility.google_tv import GoogleTVError, packages_for


class CannotConnect(Exception):
    pass


class ConnectionClosed(Exception):
    pass


class InvalidAuth(Exception):
    pass


def fake_library(remote):
    module = types.ModuleType('androidtvremote2')
    module.AndroidTVRemote = MagicMock(return_value=remote)
    module.CannotConnect, module.ConnectionClosed, module.InvalidAuth = CannotConnect, ConnectionClosed, InvalidAuth
    return module


def fake_remote():
    remote = MagicMock()
    for name in ('async_generate_cert_if_missing', 'async_start_pairing', 'async_finish_pairing', 'async_connect'):
        setattr(remote, name, AsyncMock())
    remote.async_get_name_and_mac = AsyncMock(return_value=('Living Room TV', 'aa:bb'))
    return remote


class GoogleTVTests(unittest.TestCase):
    def setUp(self):
        patcher = patch('utility.tv_adb.adb_path', side_effect=AdbError('no adb'))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_services_list_their_packages(self):
        self.assertEqual(packages_for('youtube_tv')[0], 'com.google.android.youtube.tvunplugged')
        with self.assertRaises(GoogleTVError):
            packages_for('netflix')

    def test_launch_counts_only_an_app_the_tv_reports_open(self):
        remote = fake_remote()
        remote.current_app = 'com.google.android.apps.tv.launcherx'
        opens = {'com.google.android.youtube.tv'}

        def send(package):
            if package in opens:
                remote.current_app = package
        remote.send_launch_app_command.side_effect = send
        with patch.dict(sys.modules, {'androidtvremote2': fake_library(remote)}), \
                patch.object(google_tv, 'CERT_DIR', MagicMock()), patch.object(google_tv, 'OPEN_WAIT', 0.5):
            self.assertEqual(google_tv.launch('192.168.1.50', 'youtube_tv'), 'com.google.android.youtube.tv')
            opens.clear()
            remote.current_app = 'com.tcl.browser'
            with self.assertRaisesRegex(GoogleTVError, 'didn’t open YouTube TV'):
                google_tv.launch('192.168.1.50', 'youtube_tv')

    def test_pairing_then_launch(self):
        remote = fake_remote()
        remote.send_launch_app_command.side_effect = lambda package: setattr(remote, 'current_app', package)
        with patch.dict(sys.modules, {'androidtvremote2': fake_library(remote)}), \
                patch.object(google_tv, 'CERT_DIR', MagicMock()), patch.object(google_tv, 'OPEN_WAIT', 0.5):
            google_tv.start_pairing('192.168.1.50')
            self.assertEqual(google_tv.finish_pairing('192.168.1.50', ' ab12c3 '), 'Living Room TV')
            remote.async_finish_pairing.assert_awaited_with('AB12C3')
            sent = google_tv.launch('192.168.1.50', 'youtube_tv')
        self.assertEqual(sent, 'com.google.android.youtube.tvunplugged')
        remote.send_launch_app_command.assert_called_once_with('com.google.android.youtube.tvunplugged')
        remote.disconnect.assert_called()

    def test_unpaired_tv_and_missing_library_explain_themselves(self):
        remote = fake_remote()
        remote.async_connect.side_effect = InvalidAuth()
        with patch.dict(sys.modules, {'androidtvremote2': fake_library(remote)}), \
                patch.object(google_tv, 'CERT_DIR', MagicMock()):
            with self.assertRaisesRegex(GoogleTVError, 'Pair Courtside'):
                google_tv.launch('192.168.1.50', 'espn')
        with patch.dict(sys.modules, {'androidtvremote2': None}):
            with self.assertRaisesRegex(GoogleTVError, 'isn’t installed'):
                google_tv.launch('192.168.1.50', 'espn')

    def test_adb_runs_the_youtube_tv_route_when_available(self):
        with patch('utility.tv_adb.adb_path', return_value='/opt/homebrew/bin/adb'), \
                patch('utility.tv_adb.play_youtube_tv', return_value='YouTube TV') as route:
            self.assertEqual(google_tv.launch('192.168.0.75', 'youtube_tv', 'Baylor vs Gonzaga'), 'YouTube TV')
        route.assert_called_once_with('192.168.0.75', 'Baylor vs Gonzaga', replay=False)

    def test_only_lan_addresses(self):
        with patch.dict(sys.modules, {'androidtvremote2': fake_library(fake_remote())}):
            with self.assertRaises(Exception):
                google_tv.start_pairing('8.8.8.8')


if __name__ == '__main__':
    unittest.main()
