"""App endpoints: version, update status and controls, and serving the built site."""
import json
import os
import re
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


# Watch in Chrome: the profile streaming links open in (the Mac app reads it from app-settings.json).
def _chrome_state():
    from utility import chrome_profiles
    return dict(installed=chrome_profiles.installed(), profiles=chrome_profiles.profiles(),
                courtside_profile=chrome_profiles.COURTSIDE_PROFILE, **chrome_profiles.settings())


@blueprint.get("/api/app/chrome")
def app_chrome():
    return jsonify(_chrome_state())


@blueprint.put("/api/app/chrome")
def app_chrome_update():
    from utility import chrome_profiles
    if not _same_origin():
        abort(403)
    body = request.get_json(silent=True) or {}
    try:
        chrome_profiles.save({key: body[key] for key in ("chrome", "profile") if key in body}, chrome_profiles.profiles())
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify(_chrome_state())


@blueprint.post("/api/app/chrome/open")
def app_chrome_open():
    """Open Chrome in the chosen profile on YouTube TV, to sign in once."""
    import subprocess
    from utility import chrome_profiles
    if not _same_origin():
        abort(403)
    if not chrome_profiles.installed():
        return jsonify({"error": "Google Chrome isn't installed in Applications."}), 400
    profile = (request.get_json(silent=True) or {}).get("profile") or chrome_profiles.settings().get("profile")
    try:
        chrome_profiles.open_profile(profile, chrome_profiles.profiles())
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except (OSError, subprocess.SubprocessError):
        return jsonify({"error": "Chrome didn't open. Try opening it yourself once, then try again."}), 500
    return jsonify({"opened": True})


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


@blueprint.get("/api/tv/roku")
def roku_discover():
    """Roku players on this network (SSDP), or the one at ``?host=`` when discovery is blocked."""
    from utility.roku import RokuError, device_info, discover
    host = (request.args.get("host") or "").strip()
    try:
        return jsonify({"devices": [device_info(host)] if host else discover()})
    except (RokuError, OSError) as error:
        return jsonify({"devices": [], "error": str(error)}), 400 if host else 200


@blueprint.post("/api/tv/roku/launch")
def roku_launch():
    """Open a streaming service's app on the chosen Roku."""
    from utility.roku import RokuError, launch
    payload = request.get_json(silent=True) or {}
    try:
        app_name = launch(payload.get("host"), payload.get("service"))
    except RokuError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify({"opened": app_name})


@blueprint.get("/api/tv/google")
def google_tv_discover():
    """Google TVs on this network (mDNS)."""
    from utility.google_tv import GoogleTVError, discover
    try:
        return jsonify({"devices": discover()})
    except (GoogleTVError, OSError) as error:
        return jsonify({"devices": [], "error": str(error)})


@blueprint.post("/api/tv/google/pair")
def google_tv_pair():
    """Start pairing (``{host}``: the TV shows a code) or finish it (``{host, code}``)."""
    from utility.google_tv import GoogleTVError, finish_pairing, start_pairing
    from utility.roku import RokuError
    payload = request.get_json(silent=True) or {}
    try:
        if payload.get("code"):
            return jsonify({"paired": True, "name": finish_pairing(payload.get("host"), payload["code"])})
        start_pairing(payload.get("host"))
        return jsonify({"paired": False, "waiting_for_code": True})
    except (GoogleTVError, RokuError) as error:
        return jsonify({"error": str(error)}), 400


@blueprint.post("/api/tv/google/launch")
def google_tv_launch():
    """Open a streaming service on the Google TV; YouTube TV searches for ``query`` and starts the game."""
    from utility.google_tv import GoogleTVError, launch
    from utility.roku import RokuError
    payload = request.get_json(silent=True) or {}
    try:
        sent = launch(payload.get("host"), payload.get("service"), payload.get("query"), bool(payload.get("replay")))
    except (GoogleTVError, RokuError) as error:
        return jsonify({"error": str(error)}), 400
    return jsonify({"opened": sent})


@blueprint.post("/api/tv/pivot")
def tv_pivot():
    """Show (``{host, gameid, show: true, side?}``) or hide (``{host, show: false}``) Pivot on the Google TV."""
    from utility import tv_pivot as pivot
    from utility.roku import RokuError
    from utility.tv_adb import AdbError
    payload = request.get_json(silent=True) or {}
    port = request.environ.get("SERVER_PORT") or os.getenv("PORT", "4310")
    try:
        if payload.get("show", True):
            placed = pivot.show(payload.get("host"), payload.get("gameid"), port, payload.get("side") or "right")
            return jsonify({"showing": True, **placed})
        pivot.hide(payload.get("host"))
    except (AdbError, RokuError, ValueError) as error:
        return jsonify({"error": str(error)}), 400
    return jsonify({"showing": False})


@blueprint.get("/api/tv/playback")
def tv_playback():
    """The TV's video player right now (``{playback: {package, state, position, speed, at}}`` or null): Pivot follows
    the video's own position, so pauses, buffering and skips carry over."""
    from utility.tv_app import remembered
    from utility.tv_playback import read
    host = remembered()
    return jsonify({"playback": read(host) if host else None})


@blueprint.get("/api/tv/app")
def tv_app_status():
    """The Google TV that has the Courtside app, if one's been set up (``{host}``)."""
    from utility.tv_app import status
    return jsonify(status())


@blueprint.post("/api/tv/app")
def tv_app_set_up():
    """Put Courtside on the Google TV at ``{host}`` (install, tunnel, remember) and open it unless ``open`` is false."""
    if not _same_origin():
        abort(403)
    from utility import tv_app
    from utility.roku import RokuError
    from utility.tv_adb import AdbError
    payload = request.get_json(silent=True) or {}
    port = request.environ.get("SERVER_PORT") or os.getenv("PORT", "4310")
    try:
        return jsonify(tv_app.set_up(payload.get("host"), port, open_now=payload.get("open", True) is not False))
    except (AdbError, RokuError, ValueError) as error:
        return jsonify({"error": str(error)}), 400


@blueprint.delete("/api/tv/app")
def tv_app_forget():
    """Stop keeping the TV app's connection (the app stays installed and waits)."""
    if not _same_origin():
        abort(403)
    from utility.tv_app import forget, status
    forget()
    return jsonify(status())


@blueprint.get("/api/devices")
def devices():
    """Where the TV and phone go when the Mac is off: a cloud server (address and pairing link) or the static site."""
    from utility.tv_app import cloud_server, remembered, static_site
    server = cloud_server()
    return jsonify({"cloud": server and {"url": server["url"], "pair": f"{server['url']}/pair?key={server['key']}", "code": server["key"]},
                    "static": None if server else static_site(), "tv": remembered()})


@blueprint.post("/api/tv/app/cloud")
def tv_app_cloud():
    """Give the TV app the cloud server, for when the Mac is off."""
    if not _same_origin():
        abort(403)
    from utility import tv_app
    from utility.roku import RokuError
    from utility.tv_adb import AdbError
    try:
        return jsonify(tv_app.point_tv())
    except (AdbError, RokuError) as error:
        return jsonify({"error": str(error)}), 400


@blueprint.post("/api/tv/watch")
def tv_watch():
    """Watch with Pivot on the TV app's TV: YouTube TV plays ``{gameid, query, replay}``, then Pivot opens beside it."""
    if not _same_origin():
        abort(403)
    from utility import tv_app
    from utility.tv_adb import AdbError
    payload = request.get_json(silent=True) or {}
    port = request.environ.get("SERVER_PORT") or os.getenv("PORT", "4310")
    try:
        return jsonify(tv_app.start_watch(payload.get("gameid"), payload.get("query"), payload.get("replay"), port,
                                          title=payload.get("title")))
    except AdbError as error:
        return jsonify({"error": str(error)}), 400


@blueprint.post("/api/tv/watch/exit")
def tv_watch_exit():
    """The X on the TV's Pivot panel: close Pivot and YouTube TV, and go back to Courtside where you left it."""
    if not _same_origin():
        abort(403)
    from utility import tv_app
    from utility.roku import RokuError
    from utility.tv_adb import AdbError
    try:
        return jsonify(tv_app.exit_watch())
    except (AdbError, RokuError) as error:
        return jsonify({"error": str(error)}), 400


@blueprint.get("/api/tv/watch")
def tv_watch_status():
    from utility.tv_app import watch_status
    return jsonify(watch_status())


# ---- March Lab's notebook (saved games and discards), shared with the TV app ----
# March Lab keeps its notebook in the Mac app's browser storage. The Mac app sends each season's copy here (entries and
# discarded film), and the TV app reads it. The TV can also save or discard film: each choice is applied to this copy
# at once and kept in an inbox until the Mac app takes it into its own storage (it checks every few seconds), so a
# copy the Mac sends meanwhile never undoes it. Personal: kept in .local/, never published.
NOTEBOOK_DIR = Path(__file__).resolve().parents[1] / ".local" / "march-notebook"
NOTEBOOK_SEASON = re.compile(r"^\d{4}-\d{2}$")
NOTEBOOK_MAX_BYTES = 4 * 1024 * 1024
NOTEBOOK_ID = re.compile(r"^(game|team):.{1,200}$")
EMPTY_NOTEBOOK = {"season": None, "entries": {}, "discarded": [], "updated_at": None}


def _notebook_path(season, kind="notebook"):
    return NOTEBOOK_DIR / (f"{season}.json" if kind == "notebook" else f"{season}.inbox.json")


def _read_json(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def _write_json(path, value):
    NOTEBOOK_DIR.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value))
    temporary.replace(path)


def _apply_actions(record, actions):
    """The TV's choices on top of a notebook: saves add an entry (never replacing one), discards add the ID, and
    watched marks a saved game watched (or back to saved), as March Lab's Watched button does on the Mac."""
    entries, discarded = dict(record.get("entries") or {}), list(record.get("discarded") or [])
    for action in actions:
        if action["action"] == "save":
            entries.setdefault(action["entry"]["id"], action["entry"])
        elif action["action"] == "discard" and action["id"] not in discarded:
            discarded.append(action["id"])
        elif action["action"] == "watched" and action["id"] in entries:
            entry = {key: value for key, value in entries[action["id"]].items() if key != "watched_at"}
            entries[action["id"]] = {**entry, "watched": True, "watched_at": action["at"]} if action["watched"] else {**entry, "watched": False}
    return {**record, "entries": entries, "discarded": discarded}


def _now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@blueprint.get("/api/march/notebook")
def march_notebook():
    """The newest season's notebook: ``{season, entries, discarded, updated_at}`` (empty before the Mac sends one)."""
    files = sorted(path for path in NOTEBOOK_DIR.glob("*.json") if not path.name.endswith(".inbox.json")) if NOTEBOOK_DIR.exists() else []
    record = _read_json(files[-1], None) if files else None
    return jsonify({**EMPTY_NOTEBOOK, **(record or {})})


@blueprint.put("/api/march/notebook")
def march_notebook_save():
    """The Mac app's copy of a season (``{season, entries, discarded}``), with the TV's unclaimed choices on top."""
    if not _same_origin():
        abort(403)
    if (request.content_length or 0) > NOTEBOOK_MAX_BYTES:
        return jsonify({"error": "That notebook is too large"}), 413
    payload = request.get_json(silent=True) or {}
    season, entries = str(payload.get("season") or ""), payload.get("entries")
    discarded = payload.get("discarded") or []
    if not NOTEBOOK_SEASON.match(season) or not isinstance(entries, dict) or not isinstance(discarded, list):
        return jsonify({"error": "Send {season, entries, discarded}"}), 400
    inbox = _read_json(_notebook_path(season, "inbox"), [])
    record = _apply_actions({"season": season, "entries": entries, "discarded": [str(item) for item in discarded]}, inbox)
    record["updated_at"] = _now()
    _write_json(_notebook_path(season), record)
    return jsonify({"saved": True, "count": len(record["entries"]), "updated_at": record["updated_at"]})


@blueprint.post("/api/march/notebook/action")
def march_notebook_action():
    """A choice from the TV: ``{season, action: "save", entry}``, ``{season, action: "discard", id}``, or
    ``{season, action: "watched", id, watched}``."""
    if not _same_origin():
        abort(403)
    payload = request.get_json(silent=True) or {}
    season, kind = str(payload.get("season") or ""), payload.get("action")
    if not NOTEBOOK_SEASON.match(season) or kind not in ("save", "discard", "watched"):
        return jsonify({"error": "Send {season, action: save|discard|watched}"}), 400
    import uuid
    action = {"key": uuid.uuid4().hex, "action": kind, "season": season, "at": _now()}
    if kind == "save":
        entry = payload.get("entry")
        if not isinstance(entry, dict) or not NOTEBOOK_ID.match(str(entry.get("id") or "")) or len(json.dumps(entry)) > 200_000:
            return jsonify({"error": "Send the game to save as entry"}), 400
        action["entry"] = entry
    else:
        game = str(payload.get("id") or "")
        if not NOTEBOOK_ID.match(game):
            return jsonify({"error": "Send the game's id"}), 400
        action["id"] = game
        if kind == "watched":
            if not isinstance(payload.get("watched"), bool):
                return jsonify({"error": "Send watched: true or false"}), 400
            action["watched"] = payload["watched"]
    inbox = _read_json(_notebook_path(season, "inbox"), [])
    inbox.append(action)
    _write_json(_notebook_path(season, "inbox"), inbox[-500:])
    record = _apply_actions({**EMPTY_NOTEBOOK, "season": season, **_read_json(_notebook_path(season), {})}, [action])
    record["updated_at"] = _now()
    _write_json(_notebook_path(season), record)
    return jsonify({"ok": True, "key": action["key"]})


@blueprint.get("/api/march/notebook/inbox")
def march_notebook_inbox():
    """The TV's choices the Mac app hasn't taken yet, every season: ``{actions: [...]}``."""
    actions = []
    if NOTEBOOK_DIR.exists():
        for path in sorted(NOTEBOOK_DIR.glob("*.inbox.json")):
            actions += _read_json(path, [])
    return jsonify({"actions": actions})


@blueprint.delete("/api/march/notebook/inbox")
def march_notebook_inbox_done():
    """The Mac app has these (``{keys: [...]}``): drop them from the inbox."""
    if not _same_origin():
        abort(403)
    keys = set((request.get_json(silent=True) or {}).get("keys") or [])
    if NOTEBOOK_DIR.exists():
        for path in NOTEBOOK_DIR.glob("*.inbox.json"):
            remaining = [action for action in _read_json(path, []) if action.get("key") not in keys]
            _write_json(path, remaining)
    return jsonify({"ok": True})


@blueprint.get("/api/pivot/sync/<gameid>")
def pivot_sync_get(gameid):
    """The Mac panel's sync for a game, with the server's clock (``now``, ms) so the TV can line up with it."""
    from utility.tv_pivot import get_sync
    return jsonify(get_sync(gameid))


@blueprint.put("/api/pivot/sync/<gameid>")
def pivot_sync_put(gameid):
    from utility.tv_pivot import put_sync
    payload = request.get_json(silent=True) or {}
    sync = payload.get("sync")
    if not isinstance(sync, dict) or len(str(sync)) > 2000:
        return jsonify({"error": "bad sync"}), 400
    put_sync(gameid, sync)
    return jsonify({"saved": True})


def register(app):
    app.register_blueprint(blueprint)
    if os.getenv("NCAA_SERVE_FRONTEND") != "1":
        return
    from utility.tv_app import remembered, start_keeper
    if remembered():  # Reconnect the TV app to this server.
        start_keeper(os.getenv("PORT", "4310"))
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
