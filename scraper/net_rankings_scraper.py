from datetime import datetime
from io import StringIO

import pandas as pd
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

from utility.db import get_db_connection
from utility.util import ARIZONA_TIMEZONE, get_season


URL = "https://www.ncaa.com/rankings/basketball-men/d1/ncaa-mens-basketball-net-rankings"


def parse_record(value):
    values = str(value).split("-")
    return int(values[0]), int(values[1])


def main():
    load_dotenv()
    response = requests.get(URL, timeout=30)
    response.raise_for_status()

    table = BeautifulSoup(response.content, "html.parser").find("table")
    if table is None:
        raise RuntimeError("Could not find the NET rankings table")

    df = pd.read_html(StringIO(str(table)))[0]
    ranking_date = datetime.now(ARIZONA_TIMEZONE).date()
    season = get_season(ranking_date)

    rows = []
    for _, row in df.iterrows():
        record_w, record_l = parse_record(row["Record"])
        quad_records = [parse_record(row[f"Quad {quad}"]) for quad in range(1, 5)]
        home_w, home_l = parse_record(row["Home"])
        road_w, road_l = parse_record(row["Road"])
        neutral_w, neutral_l = parse_record(row["Neutral"])
        non_div1_w, non_div1_l = parse_record(row["Non-Div I"])

        rows.append((
            season, ranking_date, int(row["Rank"]), row["School"],
            row["Conference"], int(row["Previous"]), record_w, record_l,
            *[value for pair in quad_records for value in pair],
            home_w, home_l, road_w, road_l, neutral_w, neutral_l,
            non_div1_w, non_div1_l,
        ))

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT source_name, canonical_name
                FROM name_mappings
                WHERE mapping_type = 'team' AND source = 'net'
            """)
            team_mapping = dict(cursor.fetchall())

            cursor.executemany("""
                INSERT INTO net_rankings (
                    season, ranking_date, net_rank, team, conference, previous_rank,
                    wins, losses, quad1_wins, quad1_losses, quad2_wins, quad2_losses,
                    quad3_wins, quad3_losses, quad4_wins, quad4_losses,
                    home_wins, home_losses, road_wins, road_losses,
                    neutral_wins, neutral_losses, non_div1_wins, non_div1_losses
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                          %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (ranking_date, team) DO UPDATE SET
                    season = EXCLUDED.season,
                    net_rank = EXCLUDED.net_rank,
                    conference = EXCLUDED.conference,
                    previous_rank = EXCLUDED.previous_rank,
                    wins = EXCLUDED.wins,
                    losses = EXCLUDED.losses,
                    quad1_wins = EXCLUDED.quad1_wins,
                    quad1_losses = EXCLUDED.quad1_losses,
                    quad2_wins = EXCLUDED.quad2_wins,
                    quad2_losses = EXCLUDED.quad2_losses,
                    quad3_wins = EXCLUDED.quad3_wins,
                    quad3_losses = EXCLUDED.quad3_losses,
                    quad4_wins = EXCLUDED.quad4_wins,
                    quad4_losses = EXCLUDED.quad4_losses,
                    home_wins = EXCLUDED.home_wins,
                    home_losses = EXCLUDED.home_losses,
                    road_wins = EXCLUDED.road_wins,
                    road_losses = EXCLUDED.road_losses,
                    neutral_wins = EXCLUDED.neutral_wins,
                    neutral_losses = EXCLUDED.neutral_losses,
                    non_div1_wins = EXCLUDED.non_div1_wins,
                    non_div1_losses = EXCLUDED.non_div1_losses
            """, [
                (*row[:3], team_mapping.get(row[3], row[3]), *row[4:])
                for row in rows
            ])
        conn.commit()
    finally:
        conn.close()

    print(f"Upserted {len(rows)} NET rankings for {ranking_date}")


if __name__ == "__main__":
    main()
