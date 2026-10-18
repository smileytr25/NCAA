from io import StringIO
import pandas as pd
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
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
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("user-agent=Mozilla/5.0")
    driver = webdriver.Chrome(options=options)
    
    try:
        driver.get(URL)
        
        WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.TAG_NAME, "table"))
        )

        table = BeautifulSoup(driver.page_source, "html.parser").find("table")
        if table is None:
            raise RuntimeError("Could not find the KenPom rankings table")
        
        df = pd.read_html(StringIO(str(table)))[0]
    
    finally:
        driver.quit()

    if len(df.columns) != len(COLUMNS):
        raise RuntimeError(f"Unexpected KenPom table shape: {len(df.columns)} columns")
    
    df.columns = COLUMNS
    return df


def main() -> None:
    load_dotenv()
    ranking_date = pd.Timestamp.now(tz=ARIZONA_TIMEZONE).date()
    season = get_season(ranking_date)
    df = scrape_rankings()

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
    main()
