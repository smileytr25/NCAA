"""Courtside on a cloud server (``NCAA_CLOUD=1``): the TV and phone keep working while the Mac is off.

Two things change from the Mac:

* **A key on every request.** The server is on the internet, so each request carries the access key
  (``NCAA_ACCESS_KEY``) as a cookie. A device gets it once from a pairing link, ``/pair?key=…`` (the Mac shows it, and
  puts it on the TV itself); after that the cookie keeps it signed in. Without it, pages show a short "enter your
  code" form and the API answers 401.
* **No Mac-only controls.** Updating the install, the Claude key, driving the TV over ADB, Pivot on the TV, and booklet
  PDFs all act on the Mac or the home network, so they're switched off here.

On the Mac (no ``NCAA_CLOUD``) nothing here runs.
"""
import hmac
import os
from urllib.parse import urlparse

from flask import Response, jsonify, redirect, request

COOKIE = "courtside_key"
YEAR = 365 * 24 * 3600
# Mac-only: they run git/pip, read the Mac's keychain, reach the TV over the home network, or print with Chrome.
MAC_ONLY = ("/api/app/", "/api/tv/", "/api/pivot/", "/api/booklet/export", "/api/assessments")
OPEN = ("/pair", "/api/health", "/manifest.webmanifest", "/icons/", "/favicon")


def cloud_mode():
    return os.getenv("NCAA_CLOUD") == "1"


def access_key():
    return (os.getenv("NCAA_ACCESS_KEY") or "").strip()


def _matches(given):
    key = access_key()
    return bool(key) and bool(given) and hmac.compare_digest(str(given).strip().encode(), key.encode())


def signed_in():
    return _matches(request.cookies.get(COOKIE)) or _matches(request.headers.get("X-Courtside-Key"))


def _safe_next(target):
    """Only a path on this site (never another host) to go to after pairing."""
    parsed = urlparse(target or "/")
    return parsed.path if not parsed.scheme and not parsed.netloc and parsed.path.startswith("/") else "/"


PAIR_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#0b0b0d">
<title>Courtside</title><style>
body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#0b0b0d;color:#f4f6f8;
font-family:-apple-system,system-ui,sans-serif}form{width:min(340px,86vw);text-align:center}
.ball{width:56px;height:56px;border-radius:50%;background:#ff8a3d;margin:0 auto 22px}
h1{font-size:24px;margin:0 0 8px}p{color:#a3adbb;font-size:15px;line-height:1.45;margin:0 0 22px}
input{width:100%;box-sizing:border-box;padding:14px 16px;border-radius:14px;border:1px solid #2a2a30;background:#17171a;
color:#f4f6f8;font-size:17px;text-align:center;letter-spacing:.08em}button{margin-top:12px;width:100%;padding:14px;border:0;
border-radius:14px;background:#f4f6f8;color:#0b0b0d;font-size:16px;font-weight:650}.err{color:#ff8a82;margin-top:12px}
</style></head><body><form method="post" action="/pair"><div class="ball"></div><h1>Courtside</h1>
<p>Enter the code from Courtside on your Mac (Settings › Watch on your TV) to use it on this device.</p>
<input name="key" autocomplete="one-time-code" autocapitalize="off" spellcheck="false" placeholder="Code" autofocus>
<input type="hidden" name="next" value="{next}"><button>Continue</button>{error}</form></body></html>"""


def _pair_page(error=False, status=200):
    page = PAIR_PAGE.replace("{next}", _safe_next(request.values.get("next") or request.path)).replace(
        "{error}", '<p class="err">That code didn’t match.</p>' if error else "")
    return Response(page, status=status, mimetype="text/html")


def _sign_in_response(target):
    response = redirect(_safe_next(target))
    response.set_cookie(COOKIE, access_key(), max_age=YEAR, httponly=True, samesite="Lax",
                        secure=request.is_secure or request.headers.get("X-Forwarded-Proto") == "https")
    return response


def install(app):
    """Gate every request behind the access key and switch off the Mac-only routes. No-op on the Mac."""
    if not cloud_mode():
        return
    if not access_key():
        raise SystemExit("NCAA_CLOUD=1 needs NCAA_ACCESS_KEY: the server is on the internet and must not be open.")

    @app.route("/pair", methods=["GET", "POST"])
    def pair():
        given = request.values.get("key")
        if given is None:
            return _pair_page()
        if _matches(given):
            return _sign_in_response(request.values.get("next"))
        return _pair_page(error=True, status=401)

    @app.get("/api/health")
    def health():
        return jsonify({"ok": True})

    @app.before_request
    def gate():
        path = request.path
        if path.startswith(MAC_ONLY):
            return jsonify({"error": "That only works on the Mac"}), 404
        if path.startswith(OPEN) or signed_in():
            return None
        if path.startswith("/api/") or path.startswith("/assets/"):
            return jsonify({"error": "Sign in with your Courtside code"}), 401
        return _pair_page(status=401)
