"""Research each school's mascot, traditions and location for Pivot's wardrobe.

Fetches the plain-text Wikipedia article for every athletics program in
frontend/src/data/teamThemes.json and caches it in .local/research/ (ignored).
Run: venv/bin/python scripts/research_pivot_wardrobe.py
"""
import json
from pathlib import Path
import sys
import time

import requests

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.local/research/pivot_wiki.json'
API = 'https://en.wikipedia.org/w/api.php'
HEADERS = {'User-Agent': 'courtside-local-research/1.0 (personal, non-commercial)'}


PAUSE = 3.0  # Seconds between requests; Wikipedia rate-limits faster clients.


def polite_get(params, attempts=5):
    for attempt in range(attempts):
        response = requests.get(API, params=dict(params, maxlag=5), headers=HEADERS, timeout=20)
        if response.status_code == 429 or 'maxlag' in response.text[:200]:
            wait = float(response.headers.get('Retry-After') or 0) or PAUSE * 2 ** (attempt + 1)
            time.sleep(min(120, wait))
            continue
        response.raise_for_status()
        time.sleep(PAUSE)
        return response
    raise requests.HTTPError('rate limited after retries')


def extract(title):
    response = polite_get(dict(action='query', prop='extracts', explaintext=1, redirects=1, titles=title, format='json'))
    page = next(iter(response.json()['query']['pages'].values()))
    text = page.get('extract') or ''
    if 'missing' in page or not text or 'may refer to' in text[:300]:
        return None, None
    return page.get('title'), text


def search(query):
    response = polite_get(dict(action='query', list='search', srsearch=query, srlimit=5, format='json'))
    return [hit['title'] for hit in response.json()['query']['search']]


def main():
    teams = json.loads((ROOT / 'frontend/src/data/teamThemes.json').read_text())['teams']
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    for index, team in enumerate(teams, 1):
        if team['id'] in cache and cache[team['id']].get('athletics'):
            continue
        record = dict(name=team['name'], nickname=team['nickname'])
        try:
            title, text = extract(f"{team['name']} {team['nickname']}")
            if not text:
                for candidate in search(f"{team['name']} {team['nickname']} athletics"):
                    if team['nickname'].split()[-1].lower() in candidate.lower():
                        title, text = extract(candidate)
                        if text:
                            break
            record.update(athletics_title=title, athletics=(text or '')[:60000])
        except requests.RequestException as error:
            record['error'] = str(error)[:200]
        cache[team['id']] = record
        if index % 10 == 0 or record.get('error'):
            CACHE.write_text(json.dumps(cache))
            print(f'{index}/{len(teams)}', flush=True)
    CACHE.write_text(json.dumps(cache))
    found = sum(bool(r.get('athletics')) for r in cache.values())
    print(f'done: {found}/{len(teams)} athletics articles', flush=True)


if __name__ == '__main__':
    sys.exit(main())
