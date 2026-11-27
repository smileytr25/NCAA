"""Installs without Git: friends' copies of Courtside, kept in step with the same GitHub branch through its API.

The packaged Mac app (desktop/package.sh) sets itself up from a snapshot of the repository instead of a clone, so a Mac
needs neither Git nor the Xcode tools. ``.local/install.json`` marks such an install and records where it came from:

    {"mode": "archive", "owner": "...", "repo": "...", "branch": "main", "token": "<read-only>", "commit": "<sha>"}

Updates compare that commit with the branch's latest one and download only the files that changed (removing the ones
deleted upstream), falling back to the whole snapshot when GitHub can't list the changes. The data snapshot comes from
its own branch (utility.data_branch); ``sync_data`` fetches only the parts whose checksums changed. ``.local``, the virtual environment, ``frontend/node_modules`` and the built
site are never touched. ``utility.repo_sync`` calls this module instead of Git when the install is an archive.

    python -m utility.install_source init     # record the files of a freshly unpacked snapshot (the app's setup runs it)
    python -m utility.install_source status   # what is installed and what is waiting
    python -m utility.install_source data     # bring data/sqlite up to the published snapshot
"""
import hashlib
import io
import json
import os
from pathlib import Path
from urllib.parse import quote
import sys
import tarfile

import requests

ROOT = Path(__file__).resolve().parents[1]
INSTALL_PATH = ROOT / ".local" / "install.json"
FILES_PATH = ROOT / ".local" / "install-files.json"
# Generated or personal: never part of a snapshot, never overwritten or removed by an update.
# data/sqlite comes from the data branch (sync_data), never from the code snapshot.
PRESERVED = (".local", "venv", "frontend/node_modules", "frontend/dist", ".git", "data/sqlite")
TIMEOUT = 60


def install():
    """The archive install's record, or None for a Git checkout (or anything else)."""
    try:
        data = json.loads(INSTALL_PATH.read_text())
    except (OSError, ValueError):
        return None
    return data if data.get("mode") == "archive" and data.get("owner") and data.get("repo") else None


def is_archive():
    return install() is not None and not (ROOT / ".git").exists()


def _save_install(data):
    temporary = INSTALL_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n")
    os.chmod(temporary, 0o600)        # it holds the read-only token
    temporary.replace(INSTALL_PATH)


def _session(data):
    session = requests.Session()
    session.headers.update({"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                            "User-Agent": "Courtside-desktop"})
    if data.get("token"):
        session.headers["Authorization"] = f"Bearer {data['token']}"
    return session


def _api(data, path):
    return f"https://api.github.com/repos/{data['owner']}/{data['repo']}{path}"


def _preserved(relative):
    return relative == "" or any(relative == p or relative.startswith(p + "/") for p in PRESERVED) or "__pycache__" in relative.split("/")


def current_files():
    """Every file of the installed snapshot (relative paths), as the project folder now holds them."""
    files = []
    for path in ROOT.rglob("*"):
        relative = path.relative_to(ROOT).as_posix()
        if path.is_file() and not _preserved(relative):
            files.append(relative)
    return sorted(files)


def record_files(files=None):
    FILES_PATH.write_text(json.dumps(sorted(files if files is not None else current_files())) + "\n")


def latest_commit(data=None):
    data = data or install()
    response = _session(data).get(_api(data, f"/commits/{data.get('branch', 'main')}"), timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()["sha"]


def compare(data, base, head):
    """Commits and changed files between two commits; files is None when GitHub can't list them all."""
    response = _session(data).get(_api(data, f"/compare/{base}...{head}"), timeout=TIMEOUT)
    response.raise_for_status()
    body = response.json()
    commits = [{"sha": c["sha"], "short": c["sha"][:7], "subject": (c["commit"]["message"] or "").splitlines()[0],
                "author": (c["commit"].get("author") or {}).get("name"), "date": (c["commit"].get("committer") or {}).get("date")}
               for c in body.get("commits", [])][::-1]
    entries = [{"filename": f["filename"], "status": f.get("status"), "previous": f.get("previous_filename")} for f in body.get("files", [])]
    if len(entries) >= 300:                                   # the API stops listing at 300: treat as "anything changed"
        entries = None
    files = None if entries is None else [e["filename"] for e in entries] + [e["previous"] for e in entries if e["previous"]]
    return {"behind": body.get("ahead_by", len(commits)), "commits": commits, "files": files, "entries": entries}


def status():
    """Mirror of repo_sync.status() for an archive install."""
    data = install()
    head = data.get("commit")
    latest = latest_commit(data)
    result = {"head": head, "branch": data.get("branch", "main"), "upstream": f"{data['owner']}/{data['repo']}@{data.get('branch', 'main')}",
              "dirty_files": [], "ahead": 0, "behind": 0, "commits": [], "changed": [], "latest": latest, "blocked": None}
    if head and latest != head:
        diff = compare(data, head, latest)
        result.update(behind=diff["behind"], commits=diff["commits"][:30], changed=diff["files"])
    elif not head:
        result.update(behind=1, changed=None)
    return result


def _safe(relative):
    return relative and not relative.startswith("/") and ".." not in relative.split("/") and not _preserved(relative)


def _write(relative, content, mode=None):
    destination = ROOT / relative
    if destination.is_file() and hashlib.sha256(destination.read_bytes()).digest() == hashlib.sha256(content).digest():
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".courtside-update")
    temporary.write_bytes(content)
    os.chmod(temporary, mode or (destination.stat().st_mode & 0o777 if destination.exists() else 0o644))
    temporary.replace(destination)
    return True


def _raw(data, path, ref):
    """One file's bytes at a commit (GitHub's contents API, raw)."""
    response = _session(data).get(_api(data, f"/contents/{quote(path)}?ref={ref}"), headers={"Accept": "application/vnd.github.raw"},
                                  timeout=TIMEOUT * 2)
    response.raise_for_status()
    return response.content


def apply(target=None):
    """Bring the project folder to the branch's latest commit (or `target`).

    Only the files GitHub lists as changed are downloaded; the whole snapshot only when it can't list them (300+ files,
    or no recorded commit). Returns (old commit, new commit, changed paths). Each file is written through a temporary
    name, so a crash leaves it either old or new; the commit is recorded last.
    """
    data = install()
    target = target or latest_commit(data)
    old = data.get("commit")
    entries = compare(data, old, target)["entries"] if old and old != target else None
    if entries is not None:
        files = set(json.loads(FILES_PATH.read_text())) if FILES_PATH.exists() else set(current_files())
        changed = []
        for entry in entries:
            name, previous = entry["filename"], entry["previous"]
            if previous and _safe(previous) and (ROOT / previous).is_file():
                (ROOT / previous).unlink()
                files.discard(previous)
                changed.append(previous)
            if not _safe(name):
                continue
            if entry["status"] == "removed":
                if (ROOT / name).is_file():
                    (ROOT / name).unlink()
                files.discard(name)
            elif _write(name, _raw(data, name, target)):
                files.add(name)
            changed.append(name)
        record_files(files)
        data["commit"] = target
        _save_install(data)
        return old, target, changed
    response = _session(data).get(_api(data, f"/tarball/{target}"), timeout=TIMEOUT * 5)
    response.raise_for_status()
    previous = set(json.loads(FILES_PATH.read_text())) if FILES_PATH.exists() else set(current_files())
    written, changed = set(), []
    with tarfile.open(fileobj=io.BytesIO(response.content), mode="r:gz") as archive:
        for member in archive.getmembers():
            parts = member.name.split("/", 1)
            if len(parts) < 2 or not parts[1] or not (member.isfile() or member.issym()):
                continue
            relative = parts[1]
            if _preserved(relative) or ".." in relative.split("/") or relative.startswith("/"):
                continue
            destination = ROOT / relative
            if member.issym():
                continue                                      # the repository has none; never follow one out of the folder
            content = archive.extractfile(member).read()
            written.add(relative)
            if destination.is_file() and hashlib.sha256(destination.read_bytes()).digest() == hashlib.sha256(content).digest():
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_name(destination.name + ".courtside-update")
            temporary.write_bytes(content)
            os.chmod(temporary, member.mode & 0o777 or 0o644)
            temporary.replace(destination)
            changed.append(relative)
    if not written:
        raise ValueError("The downloaded snapshot was empty")
    for relative in sorted(previous - written):              # deleted upstream
        path = ROOT / relative
        if path.is_file() and not _preserved(relative):
            path.unlink()
            changed.append(relative)
    record_files(written)
    data["commit"] = target
    _save_install(data)
    return old, target, changed


def sync_data():
    """Bring data/sqlite up to the data branch's snapshot, downloading only parts whose checksums changed.

    Returns the changed names ([] when current), or None when there is no data branch yet. The commit is pinned first
    so a publication in the middle can't mix two snapshots; every part is checked before it replaces the old one.
    """
    from utility.sqlite_sync import SNAPSHOTS, digest
    data = install()
    branch = os.getenv("NCAA_DATA_BRANCH", "data")
    response = _session(data).get(_api(data, f"/commits/{branch}"), timeout=TIMEOUT)
    if response.status_code in (404, 422):
        return None
    response.raise_for_status()
    commit = response.json()["sha"]
    manifest = json.loads(_raw(data, "data/sqlite/manifest.json", commit))
    SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    changed = []
    for part in manifest["parts"]:
        name = part["name"]
        if Path(name).name != name:
            raise ValueError("Invalid snapshot part name: " + name)
        path = SNAPSHOTS / name
        if path.exists() and digest(path) == part["sha256"]:
            continue
        content = _raw(data, f"data/sqlite/{name}", commit)
        if hashlib.sha256(content).hexdigest() != part["sha256"]:
            raise ValueError("Snapshot checksum failed: " + name)
        temporary = SNAPSHOTS / (name + ".tmp")
        temporary.write_bytes(content)
        temporary.replace(path)
        changed.append(name)
    text = json.dumps(manifest, indent=2) + "\n"
    current = SNAPSHOTS / "manifest.json"
    if not current.exists() or current.read_text() != text:
        temporary = SNAPSHOTS / "manifest.json.tmp"
        temporary.write_text(text)
        temporary.replace(current)
        changed.append("manifest.json")
    keep = {part["name"] for part in manifest["parts"]}
    for old in SNAPSHOTS.glob("database.part*.gz"):
        if old.name not in keep:
            old.unlink()
    return changed


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else "status"
    if command == "init":
        if not install():
            raise SystemExit("No archive install here (.local/install.json is missing).")
        record_files()
        print(f"Recorded {len(json.loads(FILES_PATH.read_text()))} files at {install().get('commit', '?')[:7]}")
    elif command == "status":
        print(json.dumps(status(), indent=2))
    elif command == "data":
        changed = sync_data()
        print("No data branch yet." if changed is None else f"{len(changed)} snapshot files updated.")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
