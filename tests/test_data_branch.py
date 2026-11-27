import json
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from utility import data_branch, sqlite_sync


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def database(path, rows):
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS watch_lists (id INTEGER PRIMARY KEY, name TEXT)")
        connection.execute("CREATE TABLE IF NOT EXISTS watch_list_items (id INTEGER PRIMARY KEY, watch_list_id INTEGER REFERENCES watch_lists(id))")
        connection.execute("CREATE TABLE IF NOT EXISTS games (id INTEGER PRIMARY KEY, note TEXT)")
        connection.executemany("INSERT OR IGNORE INTO games VALUES (?, ?)", [(i, "x" * 2000) for i in range(rows)])
        connection.commit()


class DataBranchTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        base = Path(self.folder.name)
        self.remote = base / "remote.git"
        git(base, "init", "--bare", "-q", str(self.remote))
        self.clones = []
        for name in ("writer", "reader"):
            clone = base / name
            git(base, "clone", "-q", str(self.remote), str(clone))
            git(clone, "config", "user.name", "Test")
            git(clone, "config", "user.email", "test@example.com")
            git(clone, "commit", "-q", "--allow-empty", "-m", "code")
            self.clones.append(clone)
        git(self.clones[0], "push", "-q", "origin", "HEAD:main")
        self.db = base / "ci.sqlite"
        database(self.db, 4000)                                # ~8 MB: a few 4 MiB parts

    def tearDown(self):
        self.folder.cleanup()

    def use(self, clone):
        return mock.patch.multiple(data_branch, ROOT=clone, SNAPSHOTS=clone / "data/sqlite")

    def publish_from_writer(self, expected):
        writer = self.clones[0]
        sqlite_sync.publish(self.db, writer / "data/sqlite", seed_personal=False)
        with self.use(writer):
            commit = data_branch.commit_snapshot("Update SQLite data [skip ci]")
            return commit, data_branch.push(commit, expected)

    def test_publication_replaces_the_branch_and_readers_fetch_only_changed_parts(self):
        first, pushed = self.publish_from_writer(None)
        self.assertTrue(pushed)
        reader = self.clones[1]
        with self.use(reader):
            changed = data_branch.sync()
        self.assertIn("manifest.json", changed)
        self.assertGreater(len(changed), 2)
        restored = sqlite_sync.restore(reader / ".local/db.sqlite", directory=reader / "data/sqlite", force=True)
        with closing(sqlite3.connect(restored)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM games").fetchone()[0], 4000)

        before = {p["name"]: p["sha256"] for p in json.loads((reader / "data/sqlite/manifest.json").read_text())["parts"]}
        database(self.db, 4100)                                # a day's new rows land at the end
        second, pushed = self.publish_from_writer(first)
        self.assertTrue(pushed)
        with self.use(reader):
            changed = data_branch.sync()
            again = data_branch.sync()
        after = json.loads((reader / "data/sqlite/manifest.json").read_text())["parts"]
        # Exactly the parts whose checksums changed were fetched, plus the manifest; a second sync fetches nothing.
        self.assertEqual(set(changed) - {"manifest.json"}, {p["name"] for p in after if before.get(p["name"]) != p["sha256"]})
        self.assertEqual(again, [])
        # The branch is always a single commit: no history accumulates.
        self.assertEqual(git(self.remote, "rev-list", "--count", "data"), "1")
        self.assertEqual(git(self.remote, "rev-parse", "data"), second)
        # Nothing appears in the reader's index or status: the snapshot stays out of the code branch.
        self.assertEqual(git(reader, "status", "--porcelain", "--untracked-files=no"), "")

    def test_a_stale_publisher_cannot_overwrite_a_newer_snapshot(self):
        first, _ = self.publish_from_writer(None)
        database(self.db, 4050)
        second, pushed = self.publish_from_writer(first)
        self.assertTrue(pushed)
        database(self.db, 4060)
        _, pushed = self.publish_from_writer(first)            # still thinks `first` is current
        self.assertFalse(pushed)
        self.assertEqual(git(self.remote, "rev-parse", "data"), second)

    def test_no_branch_yet_is_reported_not_raised(self):
        with self.use(self.clones[1]):
            self.assertIsNone(data_branch.sync())


class SnapshotChurnTests(unittest.TestCase):
    def test_new_rows_change_only_the_parts_they_touch(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            database(folder / "db.sqlite", 20000)              # ~40 MB, about ten 4 MiB parts
            out = folder / "snap"
            before = {p["name"]: p["sha256"] for p in sqlite_sync.publish(folder / "db.sqlite", out, seed_personal=False)["parts"]}
            database(folder / "db.sqlite", 20100)
            after = sqlite_sync.publish(folder / "db.sqlite", out, seed_personal=False)["parts"]
            changed = [p["name"] for p in after if before.get(p["name"]) != p["sha256"]]
            self.assertLess(len(changed), len(after))           # without a VACUUM the earlier parts are untouched


if __name__ == "__main__":
    unittest.main()
