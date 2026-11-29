import os
import unittest
from unittest.mock import patch

from flask import Flask, jsonify

from utility import cloud, remote


def cloud_app():
    app = Flask(__name__)
    with patch.dict(os.environ, {"NCAA_CLOUD": "1", "NCAA_ACCESS_KEY": "court-1234"}):
        cloud.install(app)
    app.register_blueprint(remote.blueprint)

    @app.get("/api/games/day")
    def day():
        return jsonify({"games": []})

    @app.get("/api/tv/app")
    def mac_only():
        return jsonify({"host": "192.168.0.75"})

    @app.get("/")
    def index():
        return "<html>courtside</html>"
    return app


class CloudGateTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"NCAA_CLOUD": "1", "NCAA_ACCESS_KEY": "court-1234"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.client = cloud_app().test_client()

    def test_nothing_without_the_key(self):
        self.assertEqual(self.client.get("/api/games/day").status_code, 401)
        page = self.client.get("/")
        self.assertEqual(page.status_code, 401)
        self.assertIn(b"Enter the code", page.data)
        self.assertEqual(self.client.get("/api/health").status_code, 200)

    def test_pairing_sets_a_cookie_and_goes_back_to_the_page(self):
        response = self.client.get("/pair?key=court-1234&next=/games")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/games"))
        self.assertIn("courtside_key=court-1234", response.headers["Set-Cookie"])
        self.assertIn("HttpOnly", response.headers["Set-Cookie"])
        self.assertEqual(self.client.get("/api/games/day").status_code, 200)

    def test_a_wrong_code_and_other_sites_are_refused(self):
        self.assertEqual(self.client.post("/pair", data={"key": "nope"}).status_code, 401)
        response = self.client.get("/pair?key=court-1234&next=https://evil.example/")
        self.assertEqual(response.headers["Location"], "/")  # Never sends you to another site.

    def test_the_header_works_for_the_tv_app_and_mac_routes_are_off(self):
        headers = {"X-Courtside-Key": "court-1234"}
        self.assertEqual(self.client.get("/api/games/day", headers=headers).status_code, 200)
        self.assertEqual(self.client.get("/api/tv/app", headers=headers).status_code, 404)

    def test_cloud_mode_refuses_to_start_without_a_key(self):
        with patch.dict(os.environ, {"NCAA_CLOUD": "1", "NCAA_ACCESS_KEY": ""}), self.assertRaises(SystemExit):
            cloud.install(Flask(__name__))

    def test_the_mac_is_untouched(self):
        with patch.dict(os.environ, {"NCAA_CLOUD": ""}):
            app = Flask(__name__)
            cloud.install(app)
            self.assertEqual(app.before_request_funcs, {})


class RemoteTests(unittest.TestCase):
    def setUp(self):
        remote._state.update(command=None, seen=0.0, path=None, next_id=1)

    def test_pages_the_tv_can_open(self):
        for path in ("/", "/games/2026-11-28-Elon-vs-NC State-m", "/teams/St. John's (NY)", "/forecast", "/rankings?source=net"):
            self.assertTrue(remote.allowed_page(path), path)
        for path in ("https://evil.example", "//evil.example", "/settings/../../x\n", "javascript:alert(1)", ""):
            self.assertFalse(remote.allowed_page(path), path)

    def test_a_new_tv_skips_old_commands_then_gets_new_ones(self):
        remote.send("/games/old", now=100)
        self.assertEqual(remote.check_in(-1, "/", now=101), {"latest": 1})
        remote.send("/games/new", now=102)
        self.assertEqual(remote.check_in(1, "/", now=103)["command"]["path"], "/games/new")
        self.assertNotIn("command", remote.check_in(2, "/games/new", now=104))

    def test_commands_expire_and_the_tv_shows_as_open_while_it_checks_in(self):
        remote.send("/forecast", now=100)
        self.assertNotIn("command", remote.check_in(0, "/", now=200))
        self.assertEqual(remote.status(now=205), {"online": True, "path": "/"})
        self.assertEqual(remote.status(now=300), {"online": False, "path": None})


if __name__ == "__main__":
    unittest.main()
