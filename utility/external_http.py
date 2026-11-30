"""One HTTP client for the outside data importers: retries, a rate limit per host, and clear failures.

Every importer refuses to store a response it cannot parse, so a changed layout, a refused request or an error page
never replaces good stored data. Requests carry a generic client name and nothing about the user.
"""
import json
import re
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from utility.rate_limiter import RateLimiter

USER_AGENT = 'Courtside data importer/1.0'
_limiters = {}


class SourceError(RuntimeError):
    """A source answered with something other than the data it normally serves."""


BROWSER_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
    'Accept': 'text/html,application/json,text/csv,*/*;q=0.8', 'Accept-Language': 'en-US,en;q=0.9',
}


def session(retries=3, browser=False):
    """``browser``: send a desktop browser's headers, for sites that refuse unfamiliar clients (as the KenPom
    importer does)."""
    client = requests.Session()
    if browser:
        client.headers.update(BROWSER_HEADERS)
    else:
        client.headers['User-Agent'] = USER_AGENT
    client.mount('https://', HTTPAdapter(max_retries=Retry(total=retries, backoff_factor=1, allowed_methods=['GET'],
        status_forcelist=[429, 500, 502, 503, 504], respect_retry_after_header=True)))
    return client


def limiter(host, per_minute):
    if host not in _limiters:
        _limiters[host] = RateLimiter(max_requests=per_minute, window_seconds=60)
    return _limiters[host]


def describe(text):
    """A short fingerprint of an unexpected response, for the job log (never the full body)."""
    title = re.search(r'<title[^>]*>(.*?)</title>', text or '', re.S | re.I)
    start = ' '.join((text or '')[:160].split())
    return f"{len(text or '')} bytes" + (f", title {title.group(1).strip()[:80]!r}" if title else '') + f", starts {start!r}"


def get(client, url, per_minute=30, params=None, headers=None, timeout=45):
    """GET ``url`` under the host's rate limit; returns the ``requests.Response`` or raises ``SourceError``."""
    limiter(urlparse(url).hostname, per_minute).acquire()
    try:
        response = client.get(url, params=params, headers=headers, timeout=timeout)
    except requests.RequestException as error:
        raise SourceError(f'{urlparse(url).hostname}: {type(error).__name__}') from error
    if response.status_code >= 400:
        raise SourceError(f'{response.status_code} from {urlparse(url).hostname}{urlparse(url).path}: {describe(response.text)}')
    return response


def get_json(client, url, **kwargs):
    response = get(client, url, **kwargs)
    try:
        return response.json(), response
    except (ValueError, json.JSONDecodeError) as error:
        raise SourceError(f'Expected JSON from {urlparse(url).hostname}{urlparse(url).path}: {describe(response.text)}') from error
