"""Build an analytics store from the local database.

    python -m utility.analytics build <gameid>            # print a summary
    python -m utility.analytics fixture <gameid> <dir>    # save payload + inputs for tests
    python -m utility.analytics stores                    # rebuild the frontend's fixture stores

Fetches the ESPN summary unless ``<dir>/<event>.json`` already exists.
"""
import argparse
import json
from pathlib import Path

from utility.analytics.store import build_store


def load(gameid, fixture_dir=None, fetch=None, event=None):
    """``fetch(event) -> (payload, reason)`` overrides the ESPN fetch (the booklet uses a cached, rate-limited one)."""
    from utility.db import get_db_connection
    from utility.espn_game_summary import fetch_summary, map_sides
    from utility.game_assessment import compare_prediction
    from utility.game_assessment_context import _resolver, resolve_game, team_context, verified_archive
    from utility.game_broadcasts import alias_index
    from utility.analytics.inputs import load_inputs

    connection = get_db_connection()
    try:
        game = resolve_game(connection, gameid)
        listing, mappings = game.pop('listing'), game.pop('mappings')
        if listing:
            game.update(neutral_site=listing.get('neutral_site'), venue_name=listing.get('venue_name'),
                        espn_event_id=listing.get('source_event_id') if listing.get('source') == 'espn' else None)
        event = game.get('espn_event_id') or event  # The caller's event id is a fallback when no listing matched.
        cached = Path(fixture_dir) / f'{event}.json' if fixture_dir and event else None
        if cached and cached.exists():
            payload = json.loads(cached.read_text())
        else:
            payload, reason = (fetch or fetch_summary)(event)
            if payload is None:
                raise SystemExit(f'ESPN summary unavailable: {reason}')
        mapped = map_sides(payload, game['away_team'], game['home_team'], mappings, listing) or {}
        resolve = _resolver(connection, game['season'])
        contexts, _, _ = team_context(connection, game, resolve)
        # Verified pre-tipoff archive only; reconstruction is slow and belongs to the job.
        archived = verified_archive(connection, game, alias_index(mappings))
        prediction = None
        if archived:
            prediction = dict(provenance='verified_archive', captured_at=archived['captured_at'],
                              comparison=compare_prediction(game['away_team'], game['home_team'], archived['teams'],
                                                            game['away_points'], game['home_points']))
        inputs = load_inputs(connection, game, resolve, mapped.get('ids'),
                             styles={team: contexts[team].get('style') for team in contexts}, prediction=prediction)
        return payload, inputs
    finally:
        connection.close()


FIXTURES = Path(__file__).resolve().parents[2] / 'tests/fixtures'


def fixture_store(event):
    """Build the store for one saved fixture (no database, no network)."""
    payload = json.loads((FIXTURES / 'espn' / f'{event}.json').read_text())
    inputs = json.loads((FIXTURES / 'espn' / f'{event}.inputs.json').read_text())
    store = build_store(payload, inputs)
    store['meta'].pop('build_ms', None)  # Timing varies; the fixture holds only data.
    return store


def write_fixture_stores():
    out = FIXTURES / 'analytics'
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for source in sorted((FIXTURES / 'espn').glob('*.inputs.json')):
        event = source.name.split('.')[0]
        path = out / f'{event}.store.json'
        path.write_text(json.dumps(fixture_store(event), separators=(',', ':'), sort_keys=True) + '\n')
        paths.append(path)
    return paths


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m utility.analytics')
    parser.add_argument('command', choices=('build', 'fixture', 'stores'))
    parser.add_argument('gameid', nargs='?')
    parser.add_argument('directory', nargs='?')
    args = parser.parse_args(argv)
    if args.command == 'stores':
        for path in write_fixture_stores():
            print(f'saved {path}')
        return
    if not args.gameid:
        parser.error('a gameid is required')
    payload, inputs = load(args.gameid, args.directory)
    if args.command == 'fixture':
        out = Path(args.directory or 'tests/fixtures/espn')
        out.mkdir(parents=True, exist_ok=True)
        event = inputs['game']['espn_event_id']
        keep = ('boxscore', 'header', 'plays', 'winprobability', 'pickcenter', 'gameInfo', 'format', 'meta')
        (out / f'{event}.json').write_text(json.dumps({k: payload[k] for k in keep if k in payload}, separators=(',', ':')))
        (out / f'{event}.inputs.json').write_text(json.dumps(inputs, indent=1, sort_keys=True))
        print(f'saved {out}/{event}.json and {event}.inputs.json')
        return
    store = build_store(payload, inputs)
    print(f"{store['analytics_version']} · {len(store['metrics'])} metrics · {len(store['gaps'])} gaps · "
          f"{store['meta']['build_ms']} ms · flags {store['flags']}")
    for metric in store['metrics']:
        mark = ' (below min sample)' if metric.get('below_min_sample') else ''
        print(f"[{metric['section']}] {metric['id']} ({metric['salience']}): {metric['text']}{mark}")


if __name__ == '__main__':
    main()
