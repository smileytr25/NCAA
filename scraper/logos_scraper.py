import os
import pandas as pd
import requests 
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from utility.db import get_db_connection
from utility.name_normalization import normalize_net_school_names
from utility.util import get_season

def main():
    load_dotenv()
    url = "https://www.ncaa.com/standings/basketball-men/d1"
    r = requests.get(url, timeout=30)
    if r.status_code != 200:
        raise RuntimeError("Error requesting page")

    conf_logos = {}
    tm_logos = {} 

    soup = BeautifulSoup(r.content, "html.parser")
    main_section = soup.find("div", class_="layout--has-sidebar")

    conference_logos = main_section.find_all("figure", class_="standings-conference")
    for logo in conference_logos:
        conference_name = logo.text 
        conf_logos[conference_name] = logo.find("img")["src"]

    tables = main_section.find_all("table")
    for table in tables:
        rows = table.find("tbody").find_all("tr")

        for row in rows:
            team = row.find("td")
            team_name = team.get_text(strip=True)
            tm_logos[team_name] = team.find("img")["src"]

    season = os.getenv("SEASON") or get_season()

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT source_name, canonical_name
        FROM name_mappings
        WHERE mapping_type = 'team' AND source = 'logo'
    """)
    logo_team_mapping = dict(cursor.fetchall())

    insert_query = """
        INSERT INTO logo_images (season, name, logo_url) VALUES (
        %s, %s, %s)
        ON CONFLICT (season, name) DO UPDATE SET
            logo_url = EXCLUDED.logo_url;
        """

    for conf, url in conf_logos.items():
        cursor.execute(insert_query, (season, conf, url))
    
    conn.commit() 

    for team, url in tm_logos.items():
        canonical_team = logo_team_mapping.get(team, team)
        canonical_team = normalize_net_school_names(pd.Series([canonical_team])).iloc[0]
        cursor.execute(insert_query, (season, canonical_team, url))
    
    conn.commit()

    cursor.close()
    conn.close()

if __name__ == "__main__":
    main()


