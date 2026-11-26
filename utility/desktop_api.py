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
    try:
        head = repo_sync._run_git("rev-parse", "HEAD").stdout.strip()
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
