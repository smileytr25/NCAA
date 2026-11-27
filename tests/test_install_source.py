import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import unquote

from utility import install_source, repo_sync


def snapshot(files, top="owner-repo-abc1234"):
    """A GitHub-style tarball: every path under one top folder."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, text in files.items():
            data = text.encode()
            info = tarfile.TarInfo(f"{top}/{name}")
            info.size, info.mode = len(data), 0o644
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class FakeResponse:
    def __init__(self, body, status=200):
        self.body = body
        self.status_code = status
        self.content = body if isinstance(body, bytes) else b""

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def json(self):
        return self.body


class ArchiveInstallTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        self.root = root
        for name, text in {"api.py": "old", "utility/gone.py": "x", "data/sqlite/manifest.json": "{}"}.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text)
        (root / ".local").mkdir()
        (root / ".local" / "app-settings.json").write_text('{"keep": true}')
        (root / "venv").mkdir()
        (root / "venv" / "python").write_text("keep")
        (root / ".local" / "install.json").write_text(json.dumps(
            {"mode": "archive", "owner": "o", "repo": "r", "branch": "main", "token": "t", "commit": "aaa"}))
        self.patches = [mock.patch.object(install_source, "ROOT", root),
                        mock.patch.object(install_source, "INSTALL_PATH", root / ".local" / "install.json"),
                        mock.patch.object(install_source, "FILES_PATH", root / ".local" / "install-files.json")]
        for patch in self.patches:
            patch.start()
        install_source.record_files()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        self.folder.cleanup()

    def fake_github(self, files, compare_files, data=None):
        """files: the new snapshot; compare_files: [name] or [(name, status, previous)], or None for 300+ files."""
        self.requests = []
        def get(url, **_):
            self.requests.append(url)
            if url.endswith("/commits/main"):
                return FakeResponse({"sha": "bbb"})
            if url.endswith("/commits/data"):
                return FakeResponse({"sha": "ddd"}) if data is not None else FakeResponse({}, status=404)
            if "/compare/" in url:
                entries = [{"filename": f} if isinstance(f, str) else {"filename": f[0], "status": f[1], "previous_filename": f[2]}
                           for f in (compare_files if compare_files is not None else [f"f{i}" for i in range(300)])]
                return FakeResponse({"ahead_by": 1, "files": entries,
                                     "commits": [{"sha": "bbb", "commit": {"message": "Update data\n\nbody", "author": {"name": "Trent"}, "committer": {"date": "2026-11-27"}}}]})
            if "/contents/" in url:
                path = unquote(url.split("/contents/", 1)[1].split("?", 1)[0])
                source = data if "ref=ddd" in url else files
                return FakeResponse(source[path] if isinstance(source[path], bytes) else source[path].encode())
            if "/tarball/" in url:
                return FakeResponse(snapshot(files))
            raise AssertionError(url)
        session = mock.Mock()
        session.get.side_effect = get
        session.headers = {}
        return mock.patch.object(install_source, "_session", return_value=session)

    def test_the_initial_file_record_skips_personal_and_generated_folders(self):
        recorded = json.loads((self.root / ".local" / "install-files.json").read_text())
        self.assertEqual(recorded, ["api.py", "utility/gone.py"])      # data/sqlite belongs to the data branch

    def test_status_reports_waiting_commits_and_their_files(self):
        with self.fake_github({}, ["data/sqlite/manifest.json"]):
            status = install_source.status()
        self.assertEqual((status["head"], status["latest"], status["behind"]), ("aaa", "bbb", 1))
        self.assertEqual(status["commits"][0]["subject"], "Update data")
        self.assertEqual(status["changed"], ["data/sqlite/manifest.json"])

    def test_code_updates_download_only_the_files_that_changed(self):
        files = {"api.py": "new", "utility/added.py": "y", "utility/renamed.py": "x"}
        compare = [("api.py", "modified", None), ("utility/added.py", "added", None), ("utility/renamed.py", "renamed", "utility/gone.py")]
        with self.fake_github(files, compare):
            old, new, changed = install_source.apply()
        self.assertEqual((old, new), ("aaa", "bbb"))
        self.assertEqual((self.root / "api.py").read_text(), "new")
        self.assertEqual((self.root / "utility/renamed.py").read_text(), "x")
        self.assertFalse((self.root / "utility/gone.py").exists())
        self.assertFalse(any("/tarball/" in url for url in self.requests))      # no whole-snapshot download
        self.assertEqual(sum("/contents/" in url for url in self.requests), 3)
        recorded = json.loads((self.root / ".local" / "install-files.json").read_text())
        self.assertIn("utility/renamed.py", recorded)
        self.assertNotIn("utility/gone.py", recorded)

    def test_apply_writes_changes_removes_deleted_files_and_keeps_personal_data(self):
        # Too many changes for GitHub to list: the whole snapshot is downloaded and mirrored.
        files = {"api.py": "new", "utility/added.py": "y"}
        with self.fake_github(files, None):
            old, new, changed = install_source.apply()
        self.assertEqual((old, new), ("aaa", "bbb"))
        self.assertEqual((self.root / "api.py").read_text(), "new")
        self.assertTrue((self.root / "utility" / "added.py").exists())
        self.assertFalse((self.root / "utility" / "gone.py").exists())
        self.assertEqual(sorted(changed), ["api.py", "utility/added.py", "utility/gone.py"])
        self.assertEqual((self.root / "data/sqlite/manifest.json").read_text(), "{}")   # the data snapshot isn't the code's to remove
        self.assertEqual((self.root / ".local" / "app-settings.json").read_text(), '{"keep": true}')
        self.assertEqual((self.root / "venv" / "python").read_text(), "keep")
        self.assertEqual(json.loads((self.root / ".local" / "install.json").read_text())["commit"], "bbb")

    def test_a_snapshot_cannot_write_outside_the_project_or_into_personal_folders(self):
        files = {"api.py": "new", "../escape.py": "no", ".local/install.json": "{}", "venv/python": "no"}
        with self.fake_github(files, None):
            install_source.apply()
        self.assertFalse((self.root.parent / "escape.py").exists())
        self.assertEqual((self.root / "venv" / "python").read_text(), "keep")
        self.assertEqual(json.loads((self.root / ".local" / "install.json").read_text())["mode"], "archive")

    def test_repo_sync_restarts_for_code_changes(self):
        restarts = []
        with mock.patch.object(install_source, "is_archive", return_value=True), \
                self.fake_github({"api.py": "newer"}, [("api.py", "modified", None)]):
            self.assertTrue(repo_sync.sync_once(restart=lambda: restarts.append(1)))
        self.assertEqual(restarts, [1])

    def test_data_sync_fetches_only_parts_whose_checksums_changed(self):
        snapshots = self.root / "data/sqlite"
        (snapshots / "manifest.json").unlink()
        (snapshots / "database.part000.gz").write_bytes(b"same")
        (snapshots / "database.part009.gz").write_bytes(b"stale")
        parts = {"database.part000.gz": b"same", "database.part001.gz": b"new"}
        manifest = {"format": 1, "parts": [{"name": n, "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)} for n, b in parts.items()]}
        data = {"data/sqlite/manifest.json": json.dumps(manifest).encode(), **{f"data/sqlite/{n}": b for n, b in parts.items()}}
        with mock.patch("utility.sqlite_sync.SNAPSHOTS", snapshots), self.fake_github({}, [], data=data):
            changed = install_source.sync_data()
            again = install_source.sync_data()
        self.assertEqual(sorted(changed), ["database.part001.gz", "manifest.json"])
        self.assertEqual(again, [])
        self.assertFalse((snapshots / "database.part009.gz").exists())
        self.assertFalse(any("part000" in url for url in self.requests))

    def test_no_data_branch_yet_is_reported_not_raised(self):
        with self.fake_github({}, []):
            self.assertIsNone(install_source.sync_data())


if __name__ == "__main__":
    unittest.main()
