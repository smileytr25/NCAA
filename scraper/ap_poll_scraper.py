from io import StringIO
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

from utility.db import get_db_connection
from utility.util import get_season


ARCHIVE_URL = "https://www.collegepollarchive.com"


def get_last_poll_url() -> str:
    response = requests.get(ARCHIVE_URL, timeout=30)
    response.raise_for_status()

    soup = BeautifulSoup(response.content, "html.parser")
    basketball = soup.find(
        lambda tag: tag.name in {"span", "a", "h4"}
        and "Basketball" in tag.get_text(" ", strip=True)
    )
    if basketball is None:
        raise RuntimeError("Could not find the men's basketball poll card")

    card = basketball.find_parent("div", class_="card")
    last_poll_link = (
        card.find("a", string=lambda text: text and text.strip() == "Last Poll")
        if card else None
    )
    if last_poll_link is None or not last_poll_link.get("href"):
        raise RuntimeError("Could not find the Last Poll link")

    return urljoin(ARCHIVE_URL, last_poll_link["href"])


def get_poll_rows(poll_url: str) -> list[tuple]:
    response = requests.get(poll_url, timeout=30)
    response.raise_for_status()

    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table")
    heading = soup.find("h2")
    if table is None or heading is None:
        raise RuntimeError("Could not find the AP poll table or date")

    poll_date = heading.get_text(" ", strip=True)
    df = pd.read_html(StringIO(str(table)))[0].iloc[:25].copy()
    df = df.rename(columns={"Rank": "current_rank", "Rank.2": "previous_rank"})

    df["first_place_votes"] = (
        df["Team (FPV)"].str.extract(r"\((\d+)\)$")[0].fillna(0).astype(int)
    )
    df["team"] = df["Team (FPV)"].str.replace(r"\s*\(.*\)$", "", regex=True)
    records = df["Record"].fillna("0-0")
    df["wins"] = records.str.extract(r"^(\d+)-")[0].astype(int)
    df["losses"] = records.str.extract(r"-(\d+)$")[0].astype(int)
    df["points"] = df["Points"].astype(int)

    season_label = poll_date.replace(" AP Poll", "")
    try:
        season = get_season(pd.to_datetime(season_label).date())
    except (TypeError, ValueError) as error:
        raise RuntimeError(f"Cannot determine season from AP poll date: {poll_date}") from error
    return [
        (
            season, poll_date, int(row.current_rank), row.team,
            int(row.first_place_votes), int(row.points),
            None if pd.isna(row.previous_rank) else int(row.previous_rank),
            int(row.wins), int(row.losses),
        )
        for row in df.itertuples(index=False)
    ]


def main() -> None:
    load_dotenv()
    poll_url = get_last_poll_url()
    rows = get_poll_rows(poll_url)
    if rows[0][0] != get_season():
        print(f"Latest available AP poll is from {rows[0][0]}; current season is {get_season()}. Skipped.")
        return
    conn = get_db_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT source_name, canonical_name
                FROM name_mappings
                WHERE mapping_type = 'team' AND source = 'ap'
            """)
            ap_team_mappings = dict(cursor.fetchall())
            rows = [
                (
                    season,
                    poll_date,
                    rank,
                    ap_team_mappings.get(team, team),
                    first_place_votes,
                    points,
                    previous_rank,
                    wins,
                    losses,
                )
                for season, poll_date, rank, team, first_place_votes, points,
                previous_rank, wins, losses in rows
            ]

            cursor.execute("SELECT poll_id FROM ap_polls WHERE season = %s AND poll_date = %s LIMIT 1", (rows[0][0], rows[0][1]))
            previous = cursor.fetchone()
            if previous:
                poll_id = previous[0]
            else:
                cursor.execute("SELECT COALESCE(MAX(poll_id), 0) + 1 FROM ap_polls")
                poll_id = cursor.fetchone()[0]
            rows = [(poll_id, *row) for row in rows]

            cursor.executemany("""
                INSERT INTO ap_polls (
                    poll_id, season, poll_date, rank, team, first_place_votes,
                    points, previous_rank, wins, losses
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (poll_id, team) DO UPDATE SET
                    poll_date = EXCLUDED.poll_date,
                    season = EXCLUDED.season,
                    rank = EXCLUDED.rank,
                    first_place_votes = EXCLUDED.first_place_votes,
                    points = EXCLUDED.points,
                    previous_rank = EXCLUDED.previous_rank,
                    wins = EXCLUDED.wins,
                    losses = EXCLUDED.losses
            """, rows)

            cursor.execute("DELETE FROM current_ap")
            cursor.execute("""
                INSERT INTO current_ap (
                    poll_id, season, poll_date, rank, team, first_place_votes,
                    points, previous_rank, wins, losses
                )
                SELECT poll_id, season, poll_date, rank, team, first_place_votes,
                       points, previous_rank, wins, losses
                FROM ap_polls
                WHERE poll_id = (SELECT MAX(poll_id) FROM ap_polls)
            """)
        conn.commit()
    finally:
        conn.close()

    print(f"Inserted poll {poll_id} with {len(rows)} AP poll rows from {poll_url}")


if __name__ == "__main__":
    main()
