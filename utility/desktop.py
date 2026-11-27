"""Run Courtside as a desktop app: one local server for the API and the built site.

    python -m utility.desktop serve

Before starting the API this makes sure the Python packages match
``requirements.txt`` and that ``frontend/dist`` was built from the frontend
sources in the current checkout, rebuilding only what changed. The macOS app
in ``desktop/`` runs this command, and the API runs it again after it pulls an
update, so every update arrives with a fresh build.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
DIST = FRONTEND / "dist"
STAMP_PATH = ROOT / ".local" / "desktop-build.json"
DEFAULT_PORT = 4310


def log(message):
    print(f"[courtside] {message}", flush=True)


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def _file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def _content_fingerprint():
    """Without Git (a friend's install): a digest of every frontend source file."""
    digest = hashlib.sha256()
    for path in sorted(FRONTEND.rglob("*")):
        relative = path.relative_to(FRONTEND).as_posix()
        if path.is_file() and not relative.startswith(("node_modules/", "dist/")):
            digest.update(relative.encode() + b"\0" + path.read_bytes())
    return "files-" + digest.hexdigest()


def frontend_fingerprint():
    """Identify the frontend sources: the committed tree plus any uncommitted edits."""
    if not (ROOT / ".git").exists():
        return _content_fingerprint()
    try:
        tree = _git("rev-parse", "HEAD:frontend")
        dirty = _git("status", "--porcelain", "--untracked-files=normal", "--", "frontend")
    except (OSError, subprocess.CalledProcessError):
        return None
    if not dirty:
        return tree
    digest = hashlib.sha256(tree.encode())
    for line in sorted(dirty.splitlines()):
        path = ROOT / line[3:].strip('"')
        digest.update(line.encode())
        if path.is_file():
            digest.update(path.read_bytes())
    return "dirty-" + digest.hexdigest()


def _load_stamp():
    try:
        return json.loads(STAMP_PATH.read_text())
    except (OSError, ValueError):
        return {}


def _save_stamp(stamp):
    STAMP_PATH.parent.mkdir(parents=True, exist_ok=True)
    STAMP_PATH.write_text(json.dumps(stamp, indent=2) + "\n")


def _run(command, cwd):
    log("$ " + shlex.join(command))
    subprocess.run(command, cwd=cwd, check=True)


def ensure_python_packages(stamp):
    requirements = _file_hash(ROOT / "requirements.txt")
    if requirements and stamp.get("requirements") != requirements:
        log("Python requirements changed; installing")
        uv = os.getenv("COURTSIDE_UV")
        if uv:      # the packaged app's environment is made by uv and has no pip
            _run([uv, "pip", "install", "--quiet", "--python", sys.executable, "-r", "requirements.txt"], ROOT)
        else:
            _run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                  "-r", "requirements.txt"], ROOT)
        stamp["requirements"] = requirements
        _save_stamp(stamp)


def ensure_frontend(stamp, force=False):
    npm = shutil.which("npm")
    fingerprint = frontend_fingerprint()
    current = (DIST / "index.html").exists() and fingerprint and stamp.get("frontend") == fingerprint
    if current and not force:
        return
    if not npm:
        if (DIST / "index.html").exists():
            log("npm not found; serving the existing frontend build")
            return
        raise SystemExit("npm was not found on PATH, and frontend/dist has not been built.")
    lock = _file_hash(FRONTEND / "package-lock.json")
    if not (FRONTEND / "node_modules").is_dir() or stamp.get("package_lock") != lock:
        log("Installing frontend packages")
        _run([npm, "ci", "--no-audit", "--no-fund"], FRONTEND)
        stamp["package_lock"] = lock
        _save_stamp(stamp)
    log("Building the frontend")
    env_build = os.environ.copy()
    env_build.pop("VITE_API_BASE_URL", None)  # The desktop app serves the API on the same origin.
    log("$ npm run build")
    subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True, env=env_build)
    stamp["frontend"] = fingerprint
    _save_stamp(stamp)


KEYCHAIN_SERVICE = "Courtside Claude API key"


def keychain_claude_key():
    """The Claude API key saved in Settings (macOS Keychain), for installs without a .env key."""
    try:
        return subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", "courtside", "-w"],
                              capture_output=True, text=True, timeout=10).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def build_info():
    """What the desktop shell and Settings show about this build."""
    stamp = _load_stamp()
    return {"frontend": stamp.get("frontend")}


def serve(port, rebuild=False):
    os.chdir(ROOT)
    try:
        os.setpgrp()  # Lead a process group so the app can stop the API and anything it started.
    except OSError:
        pass
    stamp = _load_stamp()
    try:
        ensure_python_packages(stamp)
    except (OSError, subprocess.CalledProcessError) as error:
        log(f"Warning: installing Python requirements failed ({error}); starting with the current packages")
    # The data snapshot comes from its own branch (utility.data_branch): fetch what changed before starting.
    from utility import repo_sync
    if repo_sync.env_enabled() and repo_sync.sync_data() is None and not (ROOT / "data/sqlite/manifest.json").exists():
        log("Warning: no data snapshot could be fetched yet")
    try:
        ensure_frontend(stamp, force=rebuild)
    except (OSError, subprocess.CalledProcessError) as error:
        if not (DIST / "index.html").exists():
            raise SystemExit(f"The frontend build failed and there is no earlier build to serve: {error}")
        log(f"Warning: the frontend build failed ({error}); serving the previous build")
    env = os.environ.copy()
    if not env.get("ANTHROPIC_API_KEY"):
        key = keychain_claude_key()
        if key:
            env["ANTHROPIC_API_KEY"] = key
    env.update({
        "NCAA_DESKTOP": "1",
        "NCAA_SERVE_FRONTEND": "1",
        "HOST": "127.0.0.1",
        "PORT": str(port),
        "FLASK_DEBUG": "0",
        # After pulling an update, come back through here so the build is refreshed.
        "NCAA_API_RESTART_COMMAND": shlex.join([sys.executable, "-m", "utility.desktop", "serve", "--port", str(port)]),
    })
    log(f"Starting the API on http://127.0.0.1:{port}")
    os.execve(sys.executable, [sys.executable, str(ROOT / "api.py")], env)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    serve_parser = sub.add_parser("serve", help="build what changed, then run the API and site")
    serve_parser.add_argument("--port", type=int, default=int(os.getenv("PORT", DEFAULT_PORT)))
    serve_parser.add_argument("--rebuild", action="store_true", help="rebuild the frontend even if it looks current")
    sub.add_parser("build", help="only bring the frontend build up to date")
    args = parser.parse_args()
    if args.command == "build":
        stamp = _load_stamp()
        ensure_frontend(stamp, force=True)
    else:
        serve(args.port, rebuild=args.rebuild)


if __name__ == "__main__":
    main()
