import os
from dotenv import load_dotenv
from utility.db import get_db_connection
from utility.util import get_season
from utility.rosters import ROSTER_SCHEMA_SQL, photo_url

def main():
    load_dotenv()
    season = os.getenv("SEASON") or get_season()
    conn = get_db_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute(ROSTER_SCHEMA_SQL)
            cursor.execute("""
                SELECT player, team, player_id
                FROM team_season_roster WHERE season = %s
                ORDER BY player, team
            """, (season,))
            players = cursor.fetchall()

            rows = [
                (season, player, team, photo_url(player_id))
                for player, team, player_id in players
            ]

            cursor.executemany("""
                INSERT INTO player_photos (season, player, team, photo_url)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (season, player, team) DO NOTHING
            """, rows)
            inserted_count = cursor.rowcount if rows else 0

        conn.commit()
        print(f"Added {inserted_count} photo entries from {len(rows)} roster players for {season}; existing corrections preserved")
        if not rows:
            print(f"No roster rows: run python -m scraper.roster_scraper --season {season} first")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
