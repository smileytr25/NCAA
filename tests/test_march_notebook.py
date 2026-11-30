import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from utility import desktop_api


class MarchNotebookTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = patch.object(desktop_api, "NOTEBOOK_DIR", Path(folder.name) / "march-notebook")
        patcher.start()
        self.addCleanup(patcher.stop)
        app = Flask(__name__)
        app.register_blueprint(desktop_api.blueprint)
        self.client = app.test_client()

    def test_empty_until_the_mac_sends_one(self):
        self.assertEqual(self.client.get("/api/march/notebook").get_json(), {"season": None, "entries": {}, "discarded": [], "updated_at": None})

    def test_the_newest_season_is_what_the_tv_reads(self):
        game = {"id": "game:2026-11-28:A|B", "kind": "game", "title": "A vs B", "gameid": "2026-11-28-A-vs-B-m", "watched": False}
        self.assertEqual(self.client.put("/api/march/notebook", json={"season": "2025-26", "entries": {}}).status_code, 200)
        saved = self.client.put("/api/march/notebook", json={"season": "2026-27", "entries": {game["id"]: game}}).get_json()
        self.assertEqual(saved["count"], 1)
        notebook = self.client.get("/api/march/notebook").get_json()
        self.assertEqual(notebook["season"], "2026-27")
        self.assertEqual(notebook["entries"][game["id"]]["gameid"], "2026-11-28-A-vs-B-m")

    def test_bad_input_and_other_sites_are_refused(self):
        self.assertEqual(self.client.put("/api/march/notebook", json={"season": "../x", "entries": {}}).status_code, 400)
        self.assertEqual(self.client.put("/api/march/notebook", json={"season": "2026-27", "entries": []}).status_code, 400)
        refused = self.client.put("/api/march/notebook", json={"season": "2026-27", "entries": {}}, headers={"Origin": "https://evil.example"})
        self.assertEqual(refused.status_code, 403)


    def test_the_tvs_choices_apply_at_once_and_survive_a_copy_from_the_mac(self):
        film = {"id": "game:2026-11-20:C|D", "kind": "game", "title": "C vs D", "gameid": "2026-11-20-C-vs-D-m"}
        self.client.put("/api/march/notebook", json={"season": "2026-27", "entries": {}, "discarded": []})
        self.assertEqual(self.client.post("/api/march/notebook/action", json={"season": "2026-27", "action": "save", "entry": film}).status_code, 200)
        self.client.post("/api/march/notebook/action", json={"season": "2026-27", "action": "discard", "id": "game:2026-11-21:E|F"})
        notebook = self.client.get("/api/march/notebook").get_json()
        self.assertIn(film["id"], notebook["entries"])
        self.assertEqual(notebook["discarded"], ["game:2026-11-21:E|F"])
        # The Mac sends its copy before it has taken the TV's choices: they stay.
        self.client.put("/api/march/notebook", json={"season": "2026-27", "entries": {}, "discarded": []})
        notebook = self.client.get("/api/march/notebook").get_json()
        self.assertIn(film["id"], notebook["entries"])
        self.assertEqual(notebook["discarded"], ["game:2026-11-21:E|F"])
        # The Mac takes them, then they leave the inbox.
        actions = self.client.get("/api/march/notebook/inbox").get_json()["actions"]
        self.assertEqual([action["action"] for action in actions], ["save", "discard"])
        self.client.delete("/api/march/notebook/inbox", json={"keys": [action["key"] for action in actions]})
        self.assertEqual(self.client.get("/api/march/notebook/inbox").get_json()["actions"], [])

    def test_a_tv_save_never_replaces_an_entry_with_notes(self):
        mine = {"id": "game:2026-11-20:C|D", "kind": "game", "title": "C vs D", "notes": "my notes"}
        self.client.put("/api/march/notebook", json={"season": "2026-27", "entries": {mine["id"]: mine}})
        self.client.post("/api/march/notebook/action", json={"season": "2026-27", "action": "save", "entry": {**mine, "notes": ""}})
        self.assertEqual(self.client.get("/api/march/notebook").get_json()["entries"][mine["id"]]["notes"], "my notes")

    def test_bad_choices_are_refused(self):
        for body in ({"season": "2026-27", "action": "delete", "id": "game:x"}, {"season": "2026-27", "action": "discard", "id": "nope"},
                     {"season": "2026-27", "action": "save", "entry": {"id": "x"}}, {"season": "bad", "action": "discard", "id": "game:x"}):
            self.assertEqual(self.client.post("/api/march/notebook/action", json=body).status_code, 400, body)


    def test_the_tv_marks_games_watched_and_back(self):
        game = {"id": "game:2026-11-20:C|D", "kind": "game", "title": "C vs D", "notes": "mine", "watched": False}
        self.client.put("/api/march/notebook", json={"season": "2026-27", "entries": {game["id"]: game}})
        self.client.post("/api/march/notebook/action", json={"season": "2026-27", "action": "watched", "id": game["id"], "watched": True})
        entry = self.client.get("/api/march/notebook").get_json()["entries"][game["id"]]
        self.assertTrue(entry["watched"])
        self.assertTrue(entry["watched_at"])
        self.assertEqual(entry["notes"], "mine")
        self.client.post("/api/march/notebook/action", json={"season": "2026-27", "action": "watched", "id": game["id"], "watched": False})
        entry = self.client.get("/api/march/notebook").get_json()["entries"][game["id"]]
        self.assertFalse(entry["watched"])
        self.assertNotIn("watched_at", entry)
        self.assertEqual(self.client.post("/api/march/notebook/action", json={"season": "2026-27", "action": "watched", "id": game["id"]}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
