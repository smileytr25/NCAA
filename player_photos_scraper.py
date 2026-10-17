import os
import unicodedata
import re 
from dotenv import load_dotenv
from db import get_db_connection
from util import get_season

SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}

def clean_name(name):
    name = re.sub(r'"[^"]+"', '', name).strip()
    name = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode()
    name = re.sub(r"[^A-Za-z0-9\- ]", '', name).strip()
    name = re.sub(r"\s+", " ", name)
    return name 

def format_player_url(player):
    base_url = "https://www.sports-reference.com/req/202511211/cbb/images/players/{}-{}{}-1.jpg"

    cleaned = clean_name(player)
    parts = cleaned.split(" ")

    if len(parts) < 2:
        return None 

    first = parts[0].lower()
    last = parts[1].lower() 

    suffix = ""

    if len(parts) >= 3:
        possible_suffix = parts[-1].lower().replace(".", "")

        if possible_suffix in SUFFIXES:
            suffix = "-" + possible_suffix
        
        else:
            middle = parts[1].replace(".", "").lower()
            last = parts[-1].lower()
            suffix = "-" + middle if middle else ""
    
    return base_url.format(first, last, suffix)

def main():
    load_dotenv()
    season = os.getenv("SEASON") or get_season()
    conn = get_db_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT DISTINCT pb.player, pb.team
                FROM players_box AS pb
                JOIN conferences AS c ON c.team = pb.team
                WHERE c.conference <> 'Not D1'
                  AND pb.player IS NOT NULL
                  AND pb.player <> 'School Totals'
                ORDER BY pb.player, pb.team
            """)
            players = cursor.fetchall()

            rows = [
                (season, player, team, format_player_url(player))
                for player, team in players
            ]

            cursor.executemany("""
                INSERT INTO player_photos (season, player, team, photo_url)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (season, player, team) DO UPDATE SET
                    photo_url = EXCLUDED.photo_url
            """, rows)

        conn.commit()
        print(f"Upserted {len(rows)} player photo entries for season {season}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
