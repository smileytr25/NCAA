import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from flask import Flask

from utility import desktop_api, repo_sync


class NotificationSettingsTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "app-settings.json"
        self.path.write_text(json.dumps({"auto_update": False}))
        self.patch = mock.patch.object(repo_sync, "SETTINGS_PATH", self.path)
        self.patch.start()
        app = Flask(__name__)
        app.register_blueprint(desktop_api.blueprint)
        self.client = app.test_client()

    def tearDown(self):
        self.patch.stop()
        self.folder.cleanup()

    def test_defaults_are_off_with_every_alert_type_ready(self):
        self.assertEqual(self.client.get("/api/app/notifications").get_json(),
                         {"enabled": False, "upsets": True, "close": True, "finals": True, "scope": "ranked_watchlist"})

    def test_updates_are_saved_beside_the_other_app_settings(self):
        response = self.client.put("/api/app/notifications", json={"enabled": True, "finals": False, "scope": "watchlist"})
        self.assertEqual(response.status_code, 200)
        saved = json.loads(self.path.read_text())
        self.assertFalse(saved["auto_update"])                     # untouched
        self.assertEqual(saved["notifications"], {"enabled": True, "upsets": True, "close": True, "finals": False, "scope": "watchlist"})

    def test_unknown_scope_is_refused(self):
        self.assertEqual(self.client.put("/api/app/notifications", json={"scope": "everything"}).status_code, 400)

    def test_other_sites_cannot_change_them(self):
        response = self.client.put("/api/app/notifications", json={"enabled": True}, headers={"Origin": "https://example.com"})
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
