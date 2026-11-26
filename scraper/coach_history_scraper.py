"""Import every season's coaches page from Sports Reference into coach_seasons.

    python -m scraper.coach_history_scraper                 # missing seasons plus the last two
    python -m scraper.coach_history_scraper --refresh       # every season again
    python -m scraper.coach_history_scraper --html-dir DIR  # use saved coaches{YEAR}.html pages where present

The table feeds the school and coach tournament history in utility.program_history,
which the bracket projection and modeling.tournament_history use. A season's row
set is replaced only after its page parses completely.
"""
import argparse
from pathlib import Path

from dotenv import load_dotenv
import requests

from scraper.roster_scraper import BASE_URL, fetch_html
from utility.db import get_db_connection
from utility.program_history import SCHEMA_SQL, parse_coaches, season_label
from utility.sqlite_compat import execute_values
from utility.util import get_season

FIRST_YEAR = 1980
COLUMNS = ("season", "school_slug", "school", "coach_slug", "coach", "since", "games", "ncaa_result", "ncaa_wins",
           "career_ncaa", "career_sweet_16", "career_final_four", "career_titles")


def save_season(connection, rows):
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM coach_seasons WHERE season = %s", (rows[0]["season"],))
        execute_values(cursor, f"INSERT INTO coach_seasons ({', '.join(COLUMNS)}) VALUES %s",
                       [tuple(row[column] for column in COLUMNS) for row in rows])
    connection.commit()


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--start", type=int, default=FIRST_YEAR, help="first season's end year")
    parser.add_argument("--end", type=int, default=int(get_season()[:4]) + 1, help="last season's end year")
    parser.add_argument("--refresh", action="store_true", help="refetch seasons already stored")
    parser.add_argument("--html-dir", type=Path, help="read coaches{YEAR}.html from here before fetching")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(SCHEMA_SQL)
            connection.commit()
            cursor.execute("SELECT DISTINCT season FROM coach_seasons")
            stored = {row[0] for row in cursor.fetchall()}
        # The last two seasons change: the current one as games are played, the previous one until its tournament ends.
        years = [year for year in range(args.start, args.end + 1)
                 if args.refresh or year >= args.end - 1 or season_label(year) not in stored]
        with requests.Session() as session:
            session.headers["User-Agent"] = "Mozilla/5.0"
            for year in years:
                saved = args.html_dir / f"coaches{year}.html" if args.html_dir else None
                if saved and saved.exists():
                    html = saved.read_text()
                else:
                    try:
                        html = fetch_html(session, f"{BASE_URL}/cbb/seasons/men/{year}-coaches.html")
                    except requests.HTTPError as error:
                        if error.response is not None and error.response.status_code in (403, 429):
                            raise RuntimeError("Source rate limited or denied access; stopping the scrape") from error
                        raise
                rows = parse_coaches(html, year)
                appearances = sum(row["ncaa_wins"] is not None for row in rows)
                if not args.dry_run:
                    save_season(connection, rows)
                print(f"{season_label(year)}: {len(rows)} coaches, {appearances} tournament teams" + (" (dry run)" if args.dry_run else " saved"), flush=True)
    finally:
        connection.close()


if __name__ == "__main__":
    main()
