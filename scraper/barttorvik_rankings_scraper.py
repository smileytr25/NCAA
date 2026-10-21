from selenium import webdriver 
from selenium.webdriver.chrome.options import Options 
from selenium.webdriver.chrome.service import Service 
from selenium.webdriver.common.by import By 
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from bs4 import BeautifulSoup
from dotenv import load_dotenv
import pandas as pd
from io import StringIO 
from utility.db import get_db_connection
from utility.util import ARIZONA_TIMEZONE, get_season

options = Options()
options.add_argument("--headless=new")
options.add_argument("--no-sandbox")
options.add_argument("--disable-dev-shm-usage")
options.add_argument("--window-size=1920,1080")
options.add_argument("--disable-blink-features=AutomationControlled")
options.add_argument("--start-maximized")
options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")

driver = webdriver.Chrome(options=options)

try:
    driver.set_page_load_timeout(45)
    driver.get("https://barttorvik.com/")

    WebDriverWait(driver, 30).until(
        lambda browser: browser.find_elements(By.CSS_SELECTOR, "table tbody tr")
    )

    html = driver.page_source

    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table")

    if table:
        df = pd.read_html(StringIO(str(table)))[0]

        df.columns = [
            "barttorvik_rank", "team", "conf", "g", "w-l", "adjoe_val_and_rank",
            "adjde_val_and_rank", "barthag_val_and_rank", "efg%_val_and_rank",
            "efgd%_val_and_rank", "tor_val_and_rank", "tord_val_and_rank",
            "orb_val_and_rank", "drb_val_and_rank", "ftr_val_and_rank",
            "ftrd_val_and_rank", "2p%_val_and_rank", "2p%d_val_and_rank",
            "3p%_val_and_rank", "3p%d_val_and_rank", "3pr_val_and_rank",
            "3prd_val_and_rank", "adjt_val_and_rank", "wab_val_and_rank"
        ]

        df = df[df["barttorvik_rank"].astype("str").str.fullmatch(r"\d+")].copy()

        df["team"] = df["team"].str.split("(").str[0].str.strip()
        df["team"] = df["team"].str.split("vs.").str[0].str.strip()

        def split_val_rank(source_col, value_col, rank_col):    
            extracted = df[source_col].astype(str).str.extract(r"^\s([+-]?\d*\,?\d+)\s+(\d+)\s*$")
            df[value_col] = pd.to_numeric(extracted[0], errors="coerce")
            df[rank_col] = pd.to_numeric(extracted[1], errors="coerce").astype("Int64")

        source_cols = [
            "adjoe_val_and_rank", "adjde_val_and_rank", "barthag_val_and_rank",
            "efg%_val_and_rank", "efgd%_val_and_rank", "tor_val_and_rank",
            "tord_val_and_rank", "orb_val_and_rank", "drb_val_and_rank",
            "ftr_val_and_rank", "ftrd_val_and_rank", "2p%_val_and_rank",
            "2p%d_val_and_rank", "2p%d_val_and_rank", "3p%_val_and_rank",
            "3p%d_val_and_rank", "3pr_val_and_rank", "3prd_val_and_rank",
            "adjt_val_and_rank", "wab_val_and_rank"
        ]

        metric_names = {
            "adjoe_val_and_rank": "adjoe", "adjde_val_and_rank": "adjde",
            "barthag_val_and_rank": "barthag", "efg%_val_and_rank": "efg_pct",
            "efgd%_val_and_rank": "efgd_pct", "tor_val_and_rank": "tor",
            "tord_val_and_rank": "tord", "orb_val_and_rank": "orb",
            "drb_val_and_rank": "drb", "ftr_val_and_rank": "ftr",
            "ftrd_val_and_rank": "ftrd", "2p%_val_and_rank": "two_p_pct",
            "2p%d_val_and_rank": "two_pd_pct", "3p%_val_and_rank": "three_p_pct",
            "3p%d_val_and_rank": "three_pd_pct", "3pr_val_and_rank": "three_pr",
            "3prd_val_and_rank": "three_prd", "adjt_val_and_rank": "adjt",
            "wab_val_and_rank": "wab",
        }

        for source_col, metric in metric_names.items():
            split_val_rank(source_col, metric, f"{metric}_rank")

        df = df.drop(columns=source_cols)

    else:
        print("Could not find table on page")
        raise RuntimeError("Could not find BartTorvik rankings table")

except Exception as e:
    print(f"Error loading BartTorvik: {e}")
    print(f"Page title: {driver.title}")
    print(f"Current URL: {driver.current_url}")
    print(driver.page_source[:1000])
    raise
    
finally:
    # Always close browser properly
    driver.quit()  

load_dotenv()
ranking_date = pd.Timestamp.now(tz=ARIZONA_TIMEZONE).date()
season = get_season(ranking_date)

with get_db_connection() as conn:
    with conn.cursor() as cursor:
        rows = [
            (season, ranking_date, *row)
            for row in df.itertuples(index=False, name=None)
        ]
        cursor.executemany("""
            INSERT INTO barttorvik_rankings (
                season, ranking_date, barttorvik_rank, team, conference, games,
                record, adjoe, adjoe_rank, adjde, adjde_rank, barthag, barthag_rank,
                efg_pct, efg_pct_rank, efgd_pct, efgd_pct_rank, tor, tor_rank,
                tord, tord_rank, orb, orb_rank, drb, drb_rank, ftr, ftr_rank,
                ftrd, ftrd_rank, two_p_pct, two_p_pct_rank, two_pd_pct,
                two_pd_pct_rank, three_p_pct, three_p_pct_rank, three_pd_pct,
                three_pd_pct_rank, three_pr, three_pr_rank, three_prd,
                three_prd_rank, adjt, adjt_rank, wab, wab_rank
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                      %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                      %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                      %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (ranking_date, team) DO UPDATE SET
                season = EXCLUDED.season,
                barttorvik_rank = EXCLUDED.barttorvik_rank,
                conference = EXCLUDED.conference,
                games = EXCLUDED.games,
                record = EXCLUDED.record,
                adjoe = EXCLUDED.adjoe, adjoe_rank = EXCLUDED.adjoe_rank,
                adjde = EXCLUDED.adjde, adjde_rank = EXCLUDED.adjde_rank,
                barthag = EXCLUDED.barthag, barthag_rank = EXCLUDED.barthag_rank,
                efg_pct = EXCLUDED.efg_pct, efg_pct_rank = EXCLUDED.efg_pct_rank,
                efgd_pct = EXCLUDED.efgd_pct, efgd_pct_rank = EXCLUDED.efgd_pct_rank,
                tor = EXCLUDED.tor, tor_rank = EXCLUDED.tor_rank,
                tord = EXCLUDED.tord, tord_rank = EXCLUDED.tord_rank,
                orb = EXCLUDED.orb, orb_rank = EXCLUDED.orb_rank,
                drb = EXCLUDED.drb, drb_rank = EXCLUDED.drb_rank,
                ftr = EXCLUDED.ftr, ftr_rank = EXCLUDED.ftr_rank,
                ftrd = EXCLUDED.ftrd, ftrd_rank = EXCLUDED.ftrd_rank,
                two_p_pct = EXCLUDED.two_p_pct, two_p_pct_rank = EXCLUDED.two_p_pct_rank,
                two_pd_pct = EXCLUDED.two_pd_pct, two_pd_pct_rank = EXCLUDED.two_pd_pct_rank,
                three_p_pct = EXCLUDED.three_p_pct, three_p_pct_rank = EXCLUDED.three_p_pct_rank,
                three_pd_pct = EXCLUDED.three_pd_pct, three_pd_pct_rank = EXCLUDED.three_pd_pct_rank,
                three_pr = EXCLUDED.three_pr, three_pr_rank = EXCLUDED.three_pr_rank,
                three_prd = EXCLUDED.three_prd, three_prd_rank = EXCLUDED.three_prd_rank,
                adjt = EXCLUDED.adjt, adjt_rank = EXCLUDED.adjt_rank,
                wab = EXCLUDED.wab, wab_rank = EXCLUDED.wab_rank
        """, rows)

print(f"Upserted {len(rows)} BartTorvik rankings for {ranking_date}")
