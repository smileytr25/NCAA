"""Record each finished game's officials, fouls and free throws from ESPN, then refit the officials' ratings.

    python -m scraper.officials_scraper                 # finished games of this and last season not yet recorded
    python -m scraper.officials_scraper --max-games 300
    python -m scraper.officials_scraper --refit-only

Summaries are read from the play-by-play cache (``.local/espn``) when present and fetched otherwise (ESPN, free,
30 a minute). A game ESPN lists no officials for is remembered as checked and not fetched again for a week.
"""
import argparse
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv

from utility.db import get_db_connection
from utility.espn_game_summary import map_sides
from utility.officials import ensure_schema, extract, refresh_ratings, store
from utility.util import arizona_today, get_season
from utility.venues import previous_season

CHECKED_SQL = """
CREATE TABLE IF NOT EXISTS officials_checked (
    espn_event_id TEXT PRIMARY KEY,
    checked_at TEXT NOT NULL,
    reason TEXT
);
"""


def pending(connection, seasons, limit):
    with connection.cursor() as cursor:
        cursor.execute(f'''SELECT b.source_event_id AS espn_event_id, b.season, b.game_date AS date, b.away_team,
                b.home_team, b.scheduled_at
            FROM game_broadcasts b
            LEFT JOIN game_officials o ON o.espn_event_id = b.source_event_id
            LEFT JOIN officials_checked c ON c.espn_event_id = b.source_event_id AND c.checked_at > %s
            WHERE b.source = 'espn' AND b.is_final AND o.espn_event_id IS NULL AND c.espn_event_id IS NULL
              AND b.season IN ({", ".join(["%s"] * len(seasons))})
            ORDER BY b.game_date DESC LIMIT %s''',
            ((datetime.now(timezone.utc) - timedelta(days=7)).isoformat(), *seasons, limit))
        names = [c[0] for c in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]


def record(connection, game, payload, mappings):
    """Store one game's officials; returns 'ok', 'no_officials' or 'unmapped'."""
    mapped = map_sides(payload, game['away_team'], game['home_team'], mappings, game)
    if not mapped:
        return 'unmapped'
    row = extract(payload, mapped['ids'], game['away_team'], game['home_team'])
    if not row:
        return 'no_officials'
    store(connection, game, row)
    return 'ok'


def main(argv=None):
    from scraper.pbp_backfill import CACHE_DIR, Fetcher
    from utility.game_assessment_context import _mappings
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--max-games', type=int, default=600)
    parser.add_argument('--per-minute', type=int, default=30)
    parser.add_argument('--refit-only', action='store_true')
    args = parser.parse_args(argv)
    load_dotenv()
    season = get_season(arizona_today())
    seasons = [previous_season(season), season]
    with get_db_connection() as connection:
        ensure_schema(connection)
        with connection.cursor() as cursor:
            cursor.execute(CHECKED_SQL)
        connection.commit()
        if not args.refit_only:
            fetch, mappings, counts = Fetcher(per_minute=args.per_minute, cache_dir=CACHE_DIR), _mappings(connection), {}
            todo = pending(connection, seasons, args.max_games)
            for game in todo:
                payload, reason = fetch(game['espn_event_id'])
                status = record(connection, game, payload, mappings) if payload else 'fetch_failed'
                counts[status] = counts.get(status, 0) + 1
                if status != 'ok':
                    with connection.cursor() as cursor:
                        cursor.execute('''INSERT INTO officials_checked (espn_event_id, checked_at, reason) VALUES (%s,%s,%s)
                            ON CONFLICT (espn_event_id) DO UPDATE SET checked_at=EXCLUDED.checked_at, reason=EXCLUDED.reason''',
                            (game['espn_event_id'], datetime.now(timezone.utc).isoformat(), status if payload else reason))
                    connection.commit()
            print(f'Officials: {len(todo)} games checked ({counts}); {fetch.fetched} fetched, {fetch.cached} cached', flush=True)
        model = refresh_ratings(connection, seasons)
        if model:
            gain = model['holdout_rmse_teams_only'] - model['holdout_rmse']
            print(f"Official ratings refit on {model['games']} games: held-out RMSE {model['holdout_rmse']:.2f} fouls/40 "
                  f"with officials vs {model['holdout_rmse_teams_only']:.2f} teams only ({gain:+.2f}); "
                  f"penalties team {model['team_penalty']}, official {model['official_penalty']}", flush=True)
        else:
            print('Official ratings: not enough games yet.', flush=True)


if __name__ == '__main__':
    main()
