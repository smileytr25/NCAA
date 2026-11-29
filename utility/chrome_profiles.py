"""Watch in Chrome: which Chrome profile Courtside opens streaming sites in.

Safari blanks protected video in screen captures, so Pivot can only read the game clock off the screen when the
game plays in Chrome. Chrome reopens in whatever profile was used last (often Guest), where you're signed out of
YouTube TV, so Courtside names the profile every time. The choice lives in ``.local/app-settings.json`` under
``watch_browser``, which the Mac app reads when it opens a streaming link.
"""
import json
import re
import subprocess
from pathlib import Path

from utility import repo_sync

LOCAL_STATE = Path.home() / 'Library/Application Support/Google/Chrome/Local State'
CHROME_APP = Path('/Applications/Google Chrome.app')
COURTSIDE_PROFILE = 'Courtside'  # A profile of its own, created by Chrome the first time it's opened.
DEFAULTS = {'chrome': True, 'profile': None}
SAFE_DIRECTORY = re.compile(r'^[A-Za-z0-9 _-]{1,64}$')
SIGN_IN_URL = 'https://tv.youtube.com/'


def installed(app=CHROME_APP):
    return app.exists()


def profiles(local_state=LOCAL_STATE):
    """Chrome's saved profiles, ``[{dir, name, email}]`` in Chrome's own order; Guest and throwaway ones left out."""
    try:
        cache = json.loads(Path(local_state).read_text()).get('profile', {}).get('info_cache', {})
    except (OSError, ValueError, AttributeError):
        return []
    if not isinstance(cache, dict):
        return []
    rows = []
    for directory, info in cache.items():
        if not isinstance(info, dict) or info.get('is_ephemeral') or info.get('is_guest') or not SAFE_DIRECTORY.match(directory):
            continue
        rows.append(dict(dir=directory, name=info.get('name') or directory, email=info.get('user_name') or None))
    return rows


def settings():
    stored = repo_sync.load_settings().get('watch_browser')
    return {**DEFAULTS, **(stored if isinstance(stored, dict) else {})}


def valid_profile(directory, known):
    return directory == COURTSIDE_PROFILE or any(row['dir'] == directory for row in known)


def save(changes, known):
    """Apply ``{chrome?, profile?}``; raises ``ValueError`` for a profile Chrome doesn't have."""
    current = settings()
    if 'chrome' in changes:
        current['chrome'] = bool(changes['chrome'])
    if 'profile' in changes:
        profile = changes['profile']
        if profile is not None and not valid_profile(profile, known):
            raise ValueError('That Chrome profile no longer exists. Pick another.')
        current['profile'] = profile
    stored = repo_sync.load_settings()
    stored['watch_browser'] = current
    repo_sync.save_settings(stored)
    return current


def command(directory, url=SIGN_IN_URL):
    """``open`` arguments that bring Chrome up in ``directory``, even when Chrome is already running."""
    if not SAFE_DIRECTORY.match(directory or ''):
        raise ValueError('Not a Chrome profile folder')
    if not str(url).startswith('https://'):
        raise ValueError('Only https links open in Chrome')
    return ['open', '-na', 'Google Chrome', '--args', f'--profile-directory={directory}', url]


def open_profile(directory, known, url=SIGN_IN_URL, run=subprocess.run):
    if not valid_profile(directory, known):
        raise ValueError('That Chrome profile no longer exists. Pick another.')
    run(command(directory, url), check=True, capture_output=True, timeout=15)
