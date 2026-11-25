"""Scrape men's AP basketball polls from College Poll Archive.

The archive has a stable ``appollid`` for every poll. The scheduled job only
needs the latest poll, while ``--all`` is intended for the historical backfill.
"""

import argparse
import re
from datetime import date
from io import StringIO
from urllib.parse import parse_qs, urlencode, urljoin, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

from utility.db import get_db_connection
from utility.rate_limiter import RateLimiter
from utility.util import get_season


ARCHIVE_URL = "https://www.collegepollarchive.com"
SEASONS_URL = f"{ARCHIVE_URL}/basketball/men/ap/seasons.cfm"
USER_AGENT = "Courtside AP poll archive scraper/1.0"
ARCHIVE_RATE_LIMITER = RateLimiter(max_requests=15, window_seconds=60)


def _session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    return session


def _get(session: requests.Session, url: str) -> requests.Response:
    """Make an archive request through the shared rolling-window limiter."""
    ARCHIVE_RATE_LIMITER.acquire()
    response = session.get(url, timeout=30)
    if response.status_code == 429:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            # The limiter protects normal traffic; honor the server's stronger
            # instruction when the archive still asks us to slow down.
            import time
            time.sleep(int(retry_after))
        ARCHIVE_RATE_LIMITER.acquire()
        response = session.get(url, timeout=30)
    response.raise_for_status()
    return response


def _poll_id(url: str) -> int | None:
    value = parse_qs(urlparse(url).query).get("appollid", [None])[0]
    return int(value) if value and value.isdigit() else None


def get_last_poll_url(session: requests.Session | None = None) -> str:
    session = session or _session()
    response = _get(session, ARCHIVE_URL)
    soup = BeautifulSoup(response.content, "html.parser")
    basketball = soup.find(
        lambda tag: tag.name in {"span", "a", "h4"}
        and "Basketball" in tag.get_text(" ", strip=True)
    )
    card = basketball.find_parent("div", class_="card") if basketball else None
    last_poll_link = (
        card.find("a", string=lambda text: text and text.strip() == "Last Poll")
        if card else None
    )
    if last_poll_link is None or not last_poll_link.get("href"):
        raise RuntimeError("Could not find the men's basketball Last Poll link")
    url = urljoin(ARCHIVE_URL, last_poll_link["href"])
    if _poll_id(url) is not None:
        return url
    # The archive's "Last Poll" link is a landing page without an ID. Its
    # poll selector contains the current poll as the final option.
    landing = _get(session, url)
    landing_soup = BeautifulSoup(landing.content, "html.parser")
    options = landing_soup.select('select[name="appollid"] option[value]')
    if not options:
        raise RuntimeError("Could not find the current AP poll ID")
    return f"{SEASONS_URL}?appollid={options[-1]['value']}"


def get_poll_urls(session: requests.Session | None = None, all_history: bool = False) -> list[str]:
    """Return unique poll URLs, either the latest page or the full archive."""
    session = session or _session()
    if not all_history:
        return [get_last_poll_url(session)]

    response = _get(session, SEASONS_URL)
    soup = BeautifulSoup(response.content, "html.parser")
    season_select = soup.find("select", attrs={"name": "seasonid"})
    season_ids = [option.get("value") for option in season_select.find_all("option")] if season_select else []
    poll_urls: dict[int, str] = {}
    for season_index, season_id in enumerate(season_ids, start=1):
        season_url = f"{SEASONS_URL}?{urlencode({'seasonid': season_id})}"
        season_response = _get(session, season_url)
        season_soup = BeautifulSoup(season_response.content, "html.parser")
        for option in season_soup.select('select[name="appollid"] option[value]'):
            poll_id = _poll_id(f"{SEASONS_URL}?appollid={option['value']}")
            if poll_id is not None:
                poll_urls[poll_id] = f"{SEASONS_URL}?appollid={poll_id}"
        if season_index % 10 == 0 or season_index == len(season_ids):
            print(
                f"Discovered archive seasons {season_index}/{len(season_ids)} "
                f"({len(poll_urls)} unique polls)",
                flush=True,
            )
    return [poll_urls[poll_id] for poll_id in sorted(poll_urls)]


def _poll_date(heading: str, poll_url: str) -> str:
    """Extract a comparable ISO date, including preseason/final pages."""
    explicit = re.search(r"([A-Z][a-z]+ \d{1,2}, \d{4})", heading)
    if explicit:
        return pd.to_datetime(explicit.group(1)).date().isoformat()
    year_match = re.search(r"\b(19\d{2}|20\d{2})\b", heading)
    if not year_match:
        raise RuntimeError(f"Cannot determine poll year from heading: {heading}")
    season_end_year = int(year_match.group(1))
    if "Preseason" in heading:
        return date(season_end_year - 1, 10, 15).isoformat()
    if "Final" in heading:
        return date(season_end_year, 4, 15).isoformat()
    raise RuntimeError(f"Cannot determine poll date from heading: {heading} ({poll_url})")


def get_poll_rows(poll_url: str, session: requests.Session | None = None) -> list[tuple]:
    session = session or _session()
    response = _get(session, poll_url)
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table")
    heading = soup.find("h2")
    poll_id = _poll_id(poll_url)
    if table is None or heading is None or poll_id is None:
        raise RuntimeError(f"Could not find the AP poll table, date, or ID: {poll_url}")

    heading_text = heading.get_text(" ", strip=True)
    poll_date = _poll_date(heading_text, poll_url)
    df = pd.read_html(StringIO(str(table)))[0].iloc[:25].copy()
    df = df.rename(columns={"Rank": "current_rank", "Rank.2": "previous_rank"})
    if not {"current_rank", "Team (FPV)"}.issubset(df.columns):
        raise RuntimeError(f"Unexpected AP table columns at {poll_url}: {df.columns.tolist()}")

    def numeric(value, default=0):
        parsed = pd.to_numeric(value, errors="coerce")
        return default if pd.isna(parsed) else int(parsed)

    df["first_place_votes"] = df["Team (FPV)"].astype(str).str.extract(r"\((\d+)\)$")[0].fillna(0).astype(int)
    df["team"] = df["Team (FPV)"].astype(str).str.replace(r"\s*\(.*\)$", "", regex=True).str.strip()
    records = df.get("Record", pd.Series(index=df.index, dtype=object)).fillna("0-0").astype(str)
    df["wins"] = records.str.extract(r"^(\d+)-")[0].fillna(0).astype(int)
    df["losses"] = records.str.extract(r"-(\d+)$")[0].fillna(0).astype(int)
    df["points"] = df.get("Points", pd.Series(index=df.index, dtype=object)).map(numeric)
    return [
        (
            poll_id, poll_date, numeric(row.current_rank), row.team,
            int(row.first_place_votes), int(row.points),
            None if pd.isna(row.previous_rank) or str(row.previous_rank).strip() in {"NR", "nan"}
            else numeric(row.previous_rank, None),
            int(row.wins), int(row.losses),
        )
        for row in df.itertuples(index=False)
        if row.team not in {"nan", "None", ""}
    ]


# AP spellings that differ from ours and have no name_mappings row. In the AP poll
# a bare "Miami" is always Miami (FL); Miami (OH) is listed as "Miami (Ohio)".
AP_TEAM_ALIASES = {"Miami": "Miami (FL)"}


def rename_stored_teams(cursor, mappings):
    """Rewrite stored polls that used an AP spelling, so history matches too. Idempotent."""
    renamed = 0
    for source, canonical in mappings.items():
        if source == canonical:
            continue
        cursor.execute("""DELETE FROM ap_polls WHERE team = %s AND EXISTS (
            SELECT 1 FROM ap_polls b WHERE b.poll_id = ap_polls.poll_id AND b.team = %s)""", (source, canonical))
        cursor.execute("UPDATE ap_polls SET team = %s WHERE team = %s", (canonical, source))
        renamed += max(cursor.rowcount, 0)
    return renamed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", dest="all_history", action="store_true", help="Backfill every available AP poll since 1949")
    args = parser.parse_args()
    load_dotenv()
    session = _session()
    poll_urls = get_poll_urls(session, all_history=args.all_history)
    print(
        f"Starting AP {'historical ' if args.all_history else ''}scrape: "
        f"{len(poll_urls)} poll(s) queued",
        flush=True,
    )
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_ap_polls_team_date ON ap_polls (team, poll_date DESC)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_ap_polls_date ON ap_polls (poll_date DESC)")
            cursor.execute("""
                SELECT source_name, canonical_name FROM name_mappings
                WHERE mapping_type = 'team' AND source = 'ap'
            """)
            mappings = {**AP_TEAM_ALIASES, **dict(cursor.fetchall())}
            renamed = rename_stored_teams(cursor, mappings)
            if renamed:
                print(f"Renamed {renamed} stored poll rows to match team names", flush=True)
            inserted_rows = 0
            for index, poll_url in enumerate(poll_urls, start=1):
                rows = get_poll_rows(poll_url, session)
                # Add the project's season label without relying on a database
                # date cast, since legacy schemas store poll_date as TEXT.
                mapped_rows = []
                for row in rows:
                    poll_id, poll_date, rank, team, fpv, points, previous_rank, wins, losses = row
                    mapped_rows.append((poll_id, get_season(poll_date), poll_date, rank,
                                       mappings.get(team, team), fpv, points, previous_rank, wins, losses))
                cursor.executemany("""
                    INSERT INTO ap_polls (
                        poll_id, season, poll_date, rank, team, first_place_votes,
                        points, previous_rank, wins, losses
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (poll_id, team) DO UPDATE SET
                        season = EXCLUDED.season, poll_date = EXCLUDED.poll_date,
                        rank = EXCLUDED.rank, first_place_votes = EXCLUDED.first_place_votes,
                        points = EXCLUDED.points, previous_rank = EXCLUDED.previous_rank,
                        wins = EXCLUDED.wins, losses = EXCLUDED.losses
                """, mapped_rows)
                inserted_rows += len(mapped_rows)
                if args.all_history and (index % 10 == 0 or index == len(poll_urls)):
                    print(
                        f"Processed polls {index}/{len(poll_urls)} "
                        f"({inserted_rows} rows)",
                        flush=True,
                    )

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
    print(f"Upserted {inserted_rows} AP rows across {len(poll_urls)} poll(s)")


if __name__ == "__main__":
    main()
