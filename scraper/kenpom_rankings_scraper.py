import argparse
from io import StringIO
import pandas as pd
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from utility.db import get_db_connection
from utility.util import ARIZONA_TIMEZONE, get_season

URL = "https://kenpom.com/index.php"

COLUMNS = [
    "kenpom_rank", "team", "conference", "record", "net_rating", "off_rating",
    "off_rating_rank", "def_rating", "def_rating_rank", "tempo", "tempo_rank",
    "luck", "luck_rank", "sos_net_rating", "sos_net_rating_rank", "sos_off_rating",
    "sos_off_rating_rank", "sos_def_rating", "sos_def_rating_rank", "ncsos_net_rating",
    "ncsos_net_rating_rank",
]

def scrape_rankings() -> pd.DataFrame:
    response = requests.get(
        URL,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
            )
        },
        timeout=30,
    )
    response.raise_for_status()
    table = BeautifulSoup(response.text, "html.parser").find("table")
    if table is None:
        raise RuntimeError("Could not find the KenPom rankings table")
    df = pd.read_html(StringIO(str(table)))[0]

    if len(df.columns) != len(COLUMNS):
        raise RuntimeError(f"Unexpected KenPom table shape: {len(df.columns)} columns")
    
    df.columns = COLUMNS
    df = df[df["kenpom_rank"].astype(str).str.fullmatch(r"\d+")].copy()
    numeric_columns = [
        column for column in COLUMNS
        if column not in {"team", "conference", "record"}
    ]
    for column in numeric_columns:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df = df.astype(object).where(pd.notna(df), None)
    return df


def main(debug=False) -> None:
    load_dotenv()
    ranking_date = pd.Timestamp.now(tz=ARIZONA_TIMEZONE).date()
    season = get_season(ranking_date)
    df = scrape_rankings()

    if debug:
        print(df.to_string(index=False))
        return

    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT source_name, canonical_name
                FROM name_mappings
                WHERE mapping_type = 'team' AND source = 'kenpom'
            """)
            
            df["team"] = df["team"].replace(dict(cursor.fetchall()))
            rows = [(season, ranking_date, *row) for row in df.itertuples(index=False, name=None)]

            cursor.executemany("""
                INSERT INTO kenpom_rankings (
                    season, ranking_date, kenpom_rank, team, conference, record,
                    net_rating, off_rating, off_rating_rank, def_rating,
                    def_rating_rank, tempo, tempo_rank, luck, luck_rank,
                    sos_net_rating, sos_net_rating_rank, sos_off_rating,
                    sos_off_rating_rank, sos_def_rating, sos_def_rating_rank,
                    ncsos_net_rating, ncsos_net_rating_rank
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                          %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (ranking_date, team) DO UPDATE SET
                    season = EXCLUDED.season, kenpom_rank = EXCLUDED.kenpom_rank,
                    conference = EXCLUDED.conference, record = EXCLUDED.record,
                    net_rating = EXCLUDED.net_rating, off_rating = EXCLUDED.off_rating,
                    off_rating_rank = EXCLUDED.off_rating_rank,
                    def_rating = EXCLUDED.def_rating,
                    def_rating_rank = EXCLUDED.def_rating_rank,
                    tempo = EXCLUDED.tempo, tempo_rank = EXCLUDED.tempo_rank,
                    luck = EXCLUDED.luck, luck_rank = EXCLUDED.luck_rank,
                    sos_net_rating = EXCLUDED.sos_net_rating,
                    sos_net_rating_rank = EXCLUDED.sos_net_rating_rank,
                    sos_off_rating = EXCLUDED.sos_off_rating,
                    sos_off_rating_rank = EXCLUDED.sos_off_rating_rank,
                    sos_def_rating = EXCLUDED.sos_def_rating,
                    sos_def_rating_rank = EXCLUDED.sos_def_rating_rank,
                    ncsos_net_rating = EXCLUDED.ncsos_net_rating,
                    ncsos_net_rating_rank = EXCLUDED.ncsos_net_rating_rank
            """, rows)

    print(f"Upserted {len(rows)} KenPom rankings for {ranking_date}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scrape KenPom rankings")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Print the scraped rankings and skip database insertion",
    )
    args = parser.parse_args()
    main(debug=args.debug)
