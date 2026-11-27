"""The SQLite snapshot (data/sqlite) lives on its own branch, one commit deep, so the repository never grows with it.

Every data job used to commit a new ~45 MB snapshot to main, so main's history grew by gigabytes a season. Now:

* ``main`` holds code only; ``data/sqlite`` is ignored there.
* ``data`` (NCAA_DATA_BRANCH) holds just ``data/sqlite``. Each publication is a new commit with no parent that replaces
  the branch (a compare-and-swap push, so two jobs can't overwrite each other), so the branch is always one snapshot.
* Checkouts fetch that single commit and copy only the parts whose checksums changed into ``data/sqlite``.

    python -m utility.data_branch sync      # bring data/sqlite up to the published snapshot
    python -m utility.data_branch init      # publish the current data/sqlite as the first snapshot (one-time move)
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BRANCH = os.getenv("NCAA_DATA_BRANCH", "data")
PATH = "data/sqlite"
SNAPSHOTS = ROOT / PATH
TIMEOUT = 300


def _git(*args, env=None, check=True, text=True):
    return subprocess.run(["git", *args], cwd=ROOT, check=check, capture_output=True, text=text, timeout=TIMEOUT,
                          env={**os.environ, **(env or {})})


def fetch(remote="origin"):
    """Fetch the published snapshot's single commit. Returns its id, or None when the branch doesn't exist yet."""
    result = _git("fetch", "--quiet", "--depth=1", "--no-tags", remote, f"+refs/heads/{BRANCH}:refs/remotes/{remote}/{BRANCH}", check=False)
    if result.returncode != 0:
        if "couldn't find remote ref" in result.stderr or "not our ref" in result.stderr:
            return None
        raise RuntimeError(result.stderr.strip() or "git fetch failed")
    return _git("rev-parse", f"refs/remotes/{remote}/{BRANCH}").stdout.strip()


def _blob(commit, name):
    return _git("cat-file", "blob", f"{commit}:{PATH}/{name}", text=False).stdout


def checkout(commit, directory=None):
    """Write the commit's snapshot into data/sqlite: changed parts only, the manifest last. Returns the changed names."""
    from utility.sqlite_sync import digest
    directory = directory or SNAPSHOTS
    manifest = json.loads(_blob(commit, "manifest.json"))
    directory.mkdir(parents=True, exist_ok=True)
    changed = []
    for part in manifest["parts"]:
        name = part["name"]
        if Path(name).name != name:
            raise ValueError("Invalid snapshot part name: " + name)
        path = directory / name
        if path.exists() and digest(path) == part["sha256"]:
            continue
        temporary = directory / (name + ".tmp")
        temporary.write_bytes(_blob(commit, name))
        if digest(temporary) != part["sha256"]:
            temporary.unlink()
            raise ValueError("Snapshot checksum failed: " + name)
        temporary.replace(path)
        changed.append(name)
    current = directory / "manifest.json"
    text = json.dumps(manifest, indent=2) + "\n"
    if not current.exists() or current.read_text() != text:
        temporary = directory / "manifest.json.tmp"
        temporary.write_text(text)
        temporary.replace(current)                      # the API reloads when the manifest changes
        changed.append("manifest.json")
    keep = {part["name"] for part in manifest["parts"]}
    for old in directory.glob("database.part*.gz"):
        if old.name not in keep:
            old.unlink()
    return changed


def sync(remote="origin"):
    """Fetch and check out the latest snapshot. Returns the changed file names ([] when current, None without a branch)."""
    commit = fetch(remote)
    return None if commit is None else checkout(commit)


def commit_snapshot(message, directory=None):
    """A parentless commit holding only data/sqlite, made without touching the index, HEAD or the working tree."""
    directory = directory or SNAPSHOTS
    with tempfile.TemporaryDirectory() as folder:
        env = {"GIT_INDEX_FILE": str(Path(folder) / "index")}
        _git("read-tree", "--empty", env=env)
        files = sorted(p.relative_to(ROOT).as_posix() for p in directory.iterdir() if p.is_file() and not p.name.endswith(".tmp"))
        _git("update-index", "--add", "--", *files, env=env)
        tree = _git("write-tree", env=env).stdout.strip()
    return _git("commit-tree", tree, "-m", message).stdout.strip()


def tree_of(commit):
    return _git("rev-parse", f"{commit}^{{tree}}").stdout.strip() if commit else None


def push(commit, expected, remote="origin"):
    """Replace the branch with `commit` only if it still points at `expected` (None: only if it doesn't exist)."""
    lease = f"--force-with-lease=refs/heads/{BRANCH}:{expected or ''}"
    return _git("push", "--quiet", lease, remote, f"{commit}:refs/heads/{BRANCH}", check=False).returncode == 0


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else "sync"
    if command == "sync":
        changed = sync()
        print("No data branch yet." if changed is None else f"{len(changed)} snapshot files updated." if changed else "Snapshot is current.")
    elif command == "init":
        if fetch() is not None:
            raise SystemExit(f"The {BRANCH} branch already exists.")
        if not (SNAPSHOTS / "manifest.json").exists():
            raise SystemExit("No data/sqlite snapshot to publish.")
        commit = commit_snapshot("Publish the SQLite snapshot [skip ci]")
        if not push(commit, None):
            raise SystemExit("The push was refused.")
        print(f"Published {commit[:7]} to {BRANCH}.")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
