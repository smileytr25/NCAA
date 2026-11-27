"""App endpoints: version, update status and controls, and serving the built site."""
import os
from pathlib import Path
from urllib.parse import urlparse

from flask import Blueprint, abort, jsonify, request, send_from_directory

from utility import repo_sync
from utility.desktop import DIST, build_info

blueprint = Blueprint("desktop", __name__)


def _same_origin():
    """Update controls run git and pip, so only this site's own pages may call them."""
    origin = request.headers.get("Origin")
    if not origin:
        return True
    return urlparse(origin).netloc == request.host


@blueprint.get("/api/app/version")
def app_version():
    from utility import install_source
    try:
        head = (install_source.install() or {}).get("commit") if install_source.is_archive() else repo_sync._run_git("rev-parse", "HEAD").stdout.strip()
    except Exception:
        head = None
    return jsonify({
        "head": head,
        "frontend_build": build_info()["frontend"],
        "desktop": os.getenv("NCAA_DESKTOP") == "1",
        "pid": os.getpid(),
        "root": str(repo_sync.ROOT),
    })


@blueprint.get("/api/app/updates")
def app_updates():
    return jsonify(repo_sync.status(fetch=request.args.get("refresh") == "1"))


@blueprint.post("/api/app/updates/apply")
def app_updates_apply():
    if not _same_origin():
        abort(403)
    current = repo_sync.status()
    if current.get("blocked"):
        return jsonify({**current, "started": False}), 409
    started = repo_sync.update_in_background()
    return jsonify({**repo_sync.status(), "started": started}), 202


@blueprint.put("/api/app/updates/settings")
def app_updates_settings():
    if not _same_origin():
        abort(403)
    body = request.get_json(silent=True) or {}
    if "auto_update" not in body:
        return jsonify({"error": "auto_update is required"}), 400
    repo_sync.set_auto_update(bool(body["auto_update"]))
    return jsonify(repo_sync.status())


# Mac notifications (sent by the Courtside app's background notifier, which reads these from app-settings.json).
NOTIFICATION_DEFAULTS = {"enabled": False, "upsets": True, "close": True, "finals": True, "scope": "ranked_watchlist"}
NOTIFICATION_SCOPES = {"ranked_watchlist", "watchlist", "all"}


def notification_settings():
    stored = repo_sync.load_settings().get("notifications")
    return {**NOTIFICATION_DEFAULTS, **(stored if isinstance(stored, dict) else {})}


@blueprint.get("/api/app/notifications")
def app_notifications():
    return jsonify(notification_settings())


@blueprint.put("/api/app/notifications")
def app_notifications_update():
    if not _same_origin():
        abort(403)
    body = request.get_json(silent=True) or {}
    current = notification_settings()
    for key in ("enabled", "upsets", "close", "finals"):
        if key in body:
            current[key] = bool(body[key])
    if "scope" in body:
        if body["scope"] not in NOTIFICATION_SCOPES:
            return jsonify({"error": f"scope must be one of {sorted(NOTIFICATION_SCOPES)}"}), 400
        current["scope"] = body["scope"]
    settings = repo_sync.load_settings()
    settings["notifications"] = current
    repo_sync.save_settings(settings)
    return jsonify(current)


# The Claude API key for Pivot. Friends' installs have no .env, so the key is pasted into Settings and kept in the
# macOS Keychain (utility.desktop reads it at startup); a key in .env still takes precedence.
@blueprint.get("/api/app/claude-key")
def app_claude_key():
    from utility.desktop import keychain_claude_key
    from dotenv import dotenv_values
    in_env_file = bool((dotenv_values(repo_sync.ROOT / ".env").get("ANTHROPIC_API_KEY") or "").strip())
    in_keychain = bool(keychain_claude_key())
    return jsonify({"configured": bool(os.getenv("ANTHROPIC_API_KEY", "").strip()) or in_keychain,
                    "source": "env" if in_env_file else "keychain" if in_keychain else None})


@blueprint.put("/api/app/claude-key")
def app_claude_key_save():
    if not _same_origin():
        abort(403)
    import subprocess
    from utility.desktop import KEYCHAIN_SERVICE
    key = str((request.get_json(silent=True) or {}).get("key", "")).strip()
    if not key.startswith("sk-ant-") or len(key) < 30 or any(c.isspace() for c in key):
        return jsonify({"error": "That doesn't look like a Claude API key (they start with sk-ant-)."}), 400
    result = subprocess.run(["security", "add-generic-password", "-U", "-s", KEYCHAIN_SERVICE, "-a", "courtside", "-w", key],
                            capture_output=True, text=True, timeout=15)
    if result.returncode != 0:
        return jsonify({"error": "The key couldn't be saved to the Keychain."}), 500
    os.environ["ANTHROPIC_API_KEY"] = key        # Pivot reads it per request: no restart needed
    return jsonify({"configured": True, "source": "keychain"})


@blueprint.delete("/api/app/claude-key")
def app_claude_key_remove():
    if not _same_origin():
        abort(403)
    import subprocess
    from utility.desktop import KEYCHAIN_SERVICE
    subprocess.run(["security", "delete-generic-password", "-s", KEYCHAIN_SERVICE, "-a", "courtside"], capture_output=True, timeout=15)
    from dotenv import dotenv_values
    if not (dotenv_values(repo_sync.ROOT / ".env").get("ANTHROPIC_API_KEY") or "").strip():
        os.environ.pop("ANTHROPIC_API_KEY", None)
    return app_claude_key()


def register(app):
    app.register_blueprint(blueprint)
    if os.getenv("NCAA_SERVE_FRONTEND") != "1":
        return
    dist = Path(DIST)

    @app.get("/")
    @app.get("/<path:path>")
    def frontend(path=""):
        if path.startswith("api/"):
            abort(404)
        target = dist / path
        if path and target.is_file() and dist in target.resolve().parents:
            if path.startswith("assets/"):  # Vite fingerprints these names.
                response = send_from_directory(dist, path, max_age=31536000)
                response.cache_control.immutable = True
                return response
            return send_from_directory(dist, path)
        response = send_from_directory(dist, "index.html")
        response.cache_control.no_cache = True
        return response
