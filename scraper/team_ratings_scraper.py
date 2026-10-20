"""Compute and persist adjusted team ratings from stored matchups."""

import pandas as pd

from utility.db import get_db_connection
from utility.team_ratings import compute_all_team_ratings


def main():
    with get_db_connection() as conn:
        matchups = pd.read_sql("SELECT * FROM matchups_w_conferences", conn)
        ratings = compute_all_team_ratings(matchups, conn=conn)
    print(f"Upserted {len(ratings)} team ratings")


if __name__ == "__main__":
    main()
