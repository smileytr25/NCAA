"""Compute and persist adjusted team ratings from stored matchups."""

import pandas as pd
from dotenv import load_dotenv

from utility.db import get_db_connection
from utility.team_ratings import compute_all_team_ratings


def main():
    load_dotenv()
    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT MAX(season) FROM matchups_w_conferences")
            season = cursor.fetchone()[0]
        if season is None:
            print("No matchups available; skipped team ratings")
            return
        matchups = pd.read_sql("SELECT * FROM matchups_w_conferences WHERE season = %s", conn, params=(season,))
        ratings = compute_all_team_ratings(matchups, conn=conn, season=season)
    print(f"Upserted {len(ratings)} team ratings for {season}")


if __name__ == "__main__":
    main()
