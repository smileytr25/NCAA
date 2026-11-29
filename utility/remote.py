"""The phone opens games on the TV: a one-command relay between them, kept by whichever server they share (the
Mac, or the cloud server when the Mac is off).

The TV app (tv/CourtsideActivity) checks in every couple of seconds from its native side, whichever server its pages
come from (``GET /api/remote/tv/next``): it says which page it's on and picks up the newest command. That check-in is
also how the phone knows Courtside is open on the TV. The phone sends ``POST /api/remote/tv {path}``. Commands last a
minute: the TV opens them while Courtside is open there.
"""
import re
import threading
import time

from flask import Blueprint, jsonify, request

blueprint = Blueprint("remote", __name__)

ONLINE_SECONDS = 12
PAGE = re.compile(r"^/(?:|games(?:/[^?#\x00-\x1f]{1,160})?|teams(?:/[^?#\x00-\x1f]{1,120})?|rankings|forecast|settings)(?:\?[\w=&%.-]{0,120})?$")

_lock = threading.Lock()
_state = {"command": None, "seen": 0.0, "path": None, "next_id": 1}


def allowed_page(path):
    return bool(PAGE.match(str(path or "")))


def send(path, now=None):
    """Queue ``path`` for the TV; returns the command."""
    with _lock:
        command = {"id": _state["next_id"], "path": path, "sent": now or time.time()}
        _state["next_id"] += 1
        _state["command"] = command
        return dict(command)


def check_in(after, path=None, now=None):
    """The TV's check-in: remember it's there (and where), and hand it a command newer than ``after``."""
    now = now or time.time()
    with _lock:
        _state["seen"] = now
        if path and allowed_page(path):
            _state["path"] = path
        command = _state["command"]
        latest = command["id"] if command else 0
        # A fresh TV (after < 0) only learns where the queue is, so it never replays an old command.
        if after < 0 or not command or command["id"] <= after or now - command["sent"] > 60:
            return {"latest": latest}
        return {"latest": latest, "command": dict(command)}


def status(now=None):
    now = now or time.time()
    with _lock:
        online = now - _state["seen"] < ONLINE_SECONDS
        return {"online": online, "path": _state["path"] if online else None}


@blueprint.post("/api/remote/tv")
def remote_send():
    path = (request.get_json(silent=True) or {}).get("path")
    if not allowed_page(path):
        return jsonify({"error": "That page can’t be opened on the TV"}), 400
    command = send(path)
    return jsonify({"sent": command["id"], "online": status()["online"]})


@blueprint.get("/api/remote/tv")
def remote_status():
    return jsonify(status())


@blueprint.get("/api/remote/tv/next")
def remote_next():
    try:
        after = int(request.args.get("after", "-1"))
    except ValueError:
        after = -1
    return jsonify(check_in(after, request.args.get("path")))
