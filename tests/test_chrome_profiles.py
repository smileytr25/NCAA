import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from utility import chrome_profiles


class ChromeProfilesTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.state = self.root / 'Local State'
        self.state.write_text(json.dumps({'profile': {'info_cache': {
            'Default': {'name': 'Your Chrome'},
            'Profile 3': {'name': 'School', 'user_name': 'me@example.edu'},
            'Guest Profile': {'name': 'Guest', 'is_guest': True},
            'Temp': {'name': 'Temp', 'is_ephemeral': True},
            'bad;dir': {'name': 'Odd'},
        }}}))
        patcher = mock.patch('utility.repo_sync.SETTINGS_PATH', self.root / 'app-settings.json')
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.folder.cleanup)

    def test_lists_real_profiles_only(self):
        rows = chrome_profiles.profiles(self.state)
        self.assertEqual([row['dir'] for row in rows], ['Default', 'Profile 3'])
        self.assertEqual(rows[1]['email'], 'me@example.edu')
        self.assertEqual(chrome_profiles.profiles(self.root / 'missing'), [])

    def test_saves_a_known_profile_and_refuses_others(self):
        known = chrome_profiles.profiles(self.state)
        self.assertEqual(chrome_profiles.save({'profile': 'Profile 3'}, known), {'chrome': True, 'profile': 'Profile 3'})
        self.assertEqual(chrome_profiles.settings()['profile'], 'Profile 3')
        self.assertEqual(chrome_profiles.save({'profile': 'Courtside', 'chrome': False}, known)['profile'], 'Courtside')
        with self.assertRaises(ValueError):
            chrome_profiles.save({'profile': 'Profile 9'}, known)

    def test_opens_chrome_in_the_profile_even_when_it_is_running(self):
        calls = []
        chrome_profiles.open_profile('Profile 3', chrome_profiles.profiles(self.state), run=lambda args, **kw: calls.append(args))
        self.assertEqual(calls, [['open', '-na', 'Google Chrome', '--args', '--profile-directory=Profile 3', 'https://tv.youtube.com/']])
        with self.assertRaises(ValueError):
            chrome_profiles.command('x', 'file:///etc/passwd')
        with self.assertRaises(ValueError):
            chrome_profiles.open_profile('Profile 9', [], run=lambda *a, **k: None)


if __name__ == '__main__':
    unittest.main()
