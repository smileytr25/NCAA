"""Import recruiting rankings (ESPN SC Next 100 and class rankings) and an NBA mock draft (Tankathon).

Each source is replaced only after it parses into a complete, plausible set, so
a layout change or failed request never clears what is already stored.

    python -m scraper.recruiting_scraper            # current freshmen class and the incoming class
    python -m scraper.recruiting_scraper --dry-run  # fetch and parse without writing
"""
import argparse
import html
import json
import re
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from utility.db import get_db_connection
from utility.game_broadcasts import alias_index, names_match
from utility.rate_limiter import RateLimiter
from utility.recruiting import RECRUITING_SCHEMA_SQL
from utility.util import get_season

PLAYER_RANKINGS_URL = "https://www.espn.com/college-sports/basketball/recruiting/playerrankings/_/class/{year}/order/true"
SEARCH_URL = "https://site.web.api.espn.com/apis/search/v2"
TEAMS_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/teams?limit=1000"
MOCK_DRAFT_URL = "https://www.tankathon.com/mock_draft"
RATE_LIMITER = RateLimiter(max_requests=40, window_seconds=60)

STARS = {"five-star": 5, "four-star": 4, "three-star": 3, "two-star": 2}
# Tankathon logo codes that differ from ESPN's NBA logo codes.
NBA_LOGO_CODES = {"uta": "utah", "was": "wsh"}


def session():
    client = requests.Session()
    client.headers["User-Agent"] = "Courtside recruiting importer/1.0"
    client.mount("https://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504], respect_retry_after_header=True)))
    return client


def fetch(client, url, **params):
    RATE_LIMITER.acquire()
    response = client.get(url, params=params or None, timeout=30)
    response.raise_for_status()
    response.encoding = "utf-8"
    return response.text


def clean(value):
    return " ".join(html.unescape(value or "").split()) or None


def number(value):
    match = re.search(r"\d+", value or "")
    return int(match.group()) if match else None


def parse_player_rankings(page, year):
    """Rows of the SC Next 100 table, in rank order."""
    soup = BeautifulSoup(page, "html.parser")
    players = []
    for row in soup.select("tr[class*=player-]"):
        cells = row.find_all("td", recursive=False)
        link = row.select_one("div.name a[href*='/player/_/id/']")
        if len(cells) < 8 or link is None:
            continue
        espn_id = re.search(r"/id/(\d+)", link["href"]).group(1)
        hometown_cell = cells[3]
        parts = [clean(part) for part in hometown_cell.stripped_strings]
        hometown, high_school = (parts + [None, None])[:2]
        state = hometown.rsplit(",", 1)[1].strip() if hometown and "," in hometown else None
        star = row.select_one("li.star")
        stars = next((STARS[cls] for cls in star.get("class", []) if cls in STARS), None) if star else None
        school = row.select_one("div.school-logo")
        school_link = school.select_one("a[href*='/school/_/id/']") if school else None
        status_box = school.select_one("div.school-status") if school else None
        status = None
        if status_box:
            name = status_box.select_one("span.school-name")
            if name:
                name.extract()
            status = clean(status_box.get_text(" "))
        players.append({
            "class_year": year, "espn_id": espn_id, "national_rank": number(cells[0].get_text()),
            "player": clean(link.get_text()), "position": clean(cells[2].get_text()),
            "hometown": hometown, "state": state, "high_school": high_school,
            "height": clean(cells[4].get_text()).replace("''", '"') if clean(cells[4].get_text()) else None,
            "weight": number(cells[5].get_text()), "stars": stars,
            "grade": number(cells[7].get_text()),
            "committed_espn_team_id": re.search(r"/id/(\d+)", school_link["href"]).group(1) if school_link else None,
            "status": status, "source_url": link["href"],
        })
    if len(players) < 90 or [p["national_rank"] for p in players[:3]] != [1, 2, 3]:
        raise ValueError(f"Class of {year}: expected the SC Next 100, parsed {len(players)} rows")
    return players


def parse_player_ranks(page):
    """Position, regional and state ranks from a recruit's profile."""
    text = " ".join(BeautifulSoup(page, "html.parser").get_text(" ").split())
    ranks = {}
    for label, key in (("POSITION", "position_rank"), ("REGIONAL", "region_rank"), ("STATE", "state_rank")):
        match = re.search(rf"(\d+)(?:st|nd|rd|th)?\s+{label}\b", text)
        ranks[key] = int(match.group(1)) if match else None
    return ranks


def class_rankings_story(client, year):
    """ESPN's newest men's class rankings story for a class, found through its search API."""
    payload = json.loads(fetch(client, SEARCH_URL, query=f"{year} men's basketball recruiting class rankings", limit=25))
    stories = []
    for group in payload.get("results", []):
        for item in group.get("contents", []):
            url = (item.get("link") or {}).get("web") or ""
            title = item.get("displayName") or item.get("headline") or ""
            if ("/mens-college-basketball/story/" in url and str(year) in url + title
                    and "class-rankings" in url and "women" not in url + title.lower()):
                stories.append((item.get("date") or "", url))
    return max(stories)[1] if stories else None


def parse_class_rankings(page, year):
    article = BeautifulSoup(page, "html.parser").select_one("div.article-body") or BeautifulSoup(page, "html.parser")
    ranks = []
    for heading in article.find_all("h2"):
        match = re.match(r"\s*(\d{1,2})\.\s*(.+)", heading.get_text(" "))
        link = heading.find("a", href=re.compile(r"/team/_/id/\d+"))
        if match and link:
            ranks.append({"class_year": year, "rank": int(match.group(1)), "espn_team_name": clean(match.group(2)),
                          "espn_team_id": re.search(r"/id/(\d+)", link["href"]).group(1)})
    if len(ranks) < 10 or ranks[0]["rank"] != 1:
        raise ValueError(f"Class of {year}: could not read the class rankings ({len(ranks)} teams)")
    return ranks


def team_lookup(client, connection, season):
    """ESPN team id -> the site's team name (or ESPN's name when the team is not Division I here)."""
    teams = json.loads(fetch(client, TEAMS_URL))["sports"][0]["leagues"][0]["teams"]
    with connection.cursor() as cursor:
        cursor.execute("SELECT team FROM conferences WHERE season = %s", (season,))
        known = [row[0] for row in cursor.fetchall()]
        cursor.execute("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type = 'team'")
        mappings = [{"source_name": source, "canonical_name": canonical} for source, canonical in cursor.fetchall()]
    from scraper.game_broadcasts_scraper import ESPN_TEAM_ALIASES
    mappings += [{"source_name": source, "canonical_name": canonical} for source, canonical in ESPN_TEAM_ALIASES.items()]
    aliases = alias_index(mappings)

    def resolve(name):
        matches = {team for team in known if name and names_match(name, team, aliases)}
        return next(iter(matches)) if len(matches) == 1 else None
    lookup = {}
    for entry in teams:
        team = entry["team"]
        candidates = [team.get("location"), team.get("shortDisplayName"), team.get("displayName")]
        matches = {name for name in known for candidate in candidates if candidate and names_match(candidate, name, aliases)}
        logo = next((logo.get("href") for logo in team.get("logos", []) if logo.get("href")), None)
        lookup[str(team["id"])] = {"team": next(iter(matches)) if len(matches) == 1 else team.get("location"),
                                   "matched": len(matches) == 1, "logo_url": logo}
    return lookup, resolve


def parse_mock_draft(page):
    soup = BeautifulSoup(page, "html.parser")
    updated = soup.select_one("time[datetime]")
    picks, round_number = [], 0
    container = soup.select_one("div.mock-rows")
    if container is None:
        raise ValueError("Mock draft: no pick table")
    for element in container.find_all("div", class_=["mock-round-label", "mock-row"]):
        classes = element.get("class", [])
        if "mock-round-label" in classes:
            round_number = number(element.get_text()) or round_number + 1
            continue
        if "mock-row" not in classes or element.select_one(".mock-row-pick-number") is None:
            continue
        logo = element.select_one(".mock-row-logo img")
        code = re.search(r"/nba/([a-z]+)\.svg", logo["src"]).group(1) if logo else None
        traded = element.select_one(".mock-row-logo img.mock-trade")
        school_position = clean(element.select_one(".mock-row-school-position").get_text(" ")) or ""
        position, _, school = (part.strip() for part in school_position.partition("|"))
        measurements = [clean(div.get_text()) for div in element.select(".mock-row-measurements .section > div")]
        stats = {}
        for stat in element.select(".stats-per-game .stat"):
            label, value = stat.select_one(".label"), stat.select_one(".value")
            if label and value:
                stats[clean(label.get_text()).lower()] = float(value.get_text()) if re.fullmatch(r"-?\d+(\.\d+)?", value.get_text().strip()) else None
        link = element.select_one(".mock-row-player a[href]")
        picks.append({
            "pick": number(element.select_one(".mock-row-pick-number").get_text()), "round": round_number or 1,
            "nba_team": logo.get("alt") if logo else None,
            "nba_logo_url": f"https://a.espncdn.com/i/teamlogos/nba/500/{NBA_LOGO_CODES.get(code, code)}.png" if code else None,
            "traded_from": traded.get("alt", "").removeprefix("From ").strip() or None if traded else None,
            "player": clean(element.select_one(".mock-row-name").get_text()), "position": position or None,
            "school": school or None,
            "height": measurements[0] if len(measurements) > 0 else None,
            "weight": number(measurements[1]) if len(measurements) > 1 else None,
            "class_label": measurements[2] if len(measurements) > 2 else None,
            "age": float(re.search(r"[\d.]+", measurements[3]).group()) if len(measurements) > 3 and re.search(r"[\d.]+", measurements[3]) else None,
            "stats": stats, "source_url": f"https://www.tankathon.com{link['href']}" if link else MOCK_DRAFT_URL,
        })
    if len(picks) < 30 or picks[0]["pick"] != 1:
        raise ValueError(f"Mock draft: expected at least a full first round, parsed {len(picks)} picks")
    title = clean(soup.title.get_text()) if soup.title else ""
    draft_year = number(re.search(r"(20\d\d) NBA Mock Draft", title).group(1)) if re.search(r"(20\d\d) NBA Mock Draft", title) else None
    return picks, (updated["datetime"] if updated else None), draft_year


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--season", default=get_season())
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    end_year = int(args.season[:4]) + 1
    # The season's freshmen are the class that finished high school that spring.
    classes = (end_year - 1, end_year)
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    connection = get_db_connection()
    try:
        if not args.dry_run:
            with connection.cursor() as cursor:
                cursor.execute(RECRUITING_SCHEMA_SQL)
            connection.commit()
        with session() as client:
            teams, resolve_team = team_lookup(client, connection, args.season)
            connection.rollback()
            for year in classes:
                players = parse_player_rankings(fetch(client, PLAYER_RANKINGS_URL.format(year=year)), year)
                for player in players:
                    try:
                        player.update(parse_player_ranks(fetch(client, player["source_url"])))
                    except requests.RequestException as error:
                        print(f"  {player['player']}: profile unavailable ({error})", flush=True)
                        player.update(position_rank=None, region_rank=None, state_rank=None)
                    team = teams.get(player["committed_espn_team_id"] or "", {})
                    player["committed_team"] = team.get("team")
                    player["committed_logo_url"] = team.get("logo_url")
                story = class_rankings_story(client, year)
                ranks = parse_class_rankings(fetch(client, story), year) if story else []
                for row in ranks:
                    team = teams.get(row["espn_team_id"], {})
                    row.update(team=team.get("team") or row["espn_team_name"], logo_url=team.get("logo_url"), source_url=story)
                committed = sum(1 for player in players if player["committed_team"])
                print(f"Class of {year}: {len(players)} players ({committed} committed), {len(ranks)} ranked classes", flush=True)
                if args.dry_run:
                    continue
                with connection.cursor() as cursor:
                    cursor.execute("DELETE FROM recruits WHERE class_year = %s", (year,))
                    cursor.executemany("""
                        INSERT INTO recruits (class_year, espn_id, national_rank, position_rank, region_rank, state_rank,
                            player, position, hometown, state, high_school, height, weight, stars, grade, status,
                            committed_espn_team_id, committed_team, committed_logo_url, source, source_url, fetched_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'espn', %s, %s)
                    """, [(p["class_year"], p["espn_id"], p["national_rank"], p["position_rank"], p["region_rank"],
                           p["state_rank"], p["player"], p["position"], p["hometown"], p["state"], p["high_school"],
                           p["height"], p["weight"], p["stars"], p["grade"], p["status"], p["committed_espn_team_id"],
                           p["committed_team"], p["committed_logo_url"], p["source_url"], fetched_at) for p in players])
                    if ranks:
                        cursor.execute("DELETE FROM recruiting_class_ranks WHERE class_year = %s", (year,))
                        cursor.executemany("""
                            INSERT INTO recruiting_class_ranks (class_year, rank, team, espn_team_id, logo_url, source, source_url, fetched_at)
                            VALUES (%s, %s, %s, %s, %s, 'espn', %s, %s)
                        """, [(r["class_year"], r["rank"], r["team"], r["espn_team_id"], r["logo_url"], r["source_url"], fetched_at) for r in ranks])
                connection.commit()

            picks, updated, draft_year = parse_mock_draft(fetch(client, MOCK_DRAFT_URL))
            for pick in picks:
                pick["college_team"] = resolve_team(pick["school"])
            print(f"Mock draft {draft_year or ''}: {len(picks)} picks, {sum(bool(p['college_team']) for p in picks)} from Division I teams (updated {updated or 'unknown'})", flush=True)
            if not args.dry_run:
                with connection.cursor() as cursor:
                    cursor.execute("DELETE FROM nba_mock_draft WHERE source = 'tankathon'")
                    cursor.executemany("""
                        INSERT INTO nba_mock_draft (source, draft_year, pick, round, nba_team, nba_logo_url, traded_from,
                            player, position, school, college_team, height, weight, class_label, age, stats, source_url, source_updated_at, fetched_at)
                        VALUES ('tankathon', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, [(draft_year, p["pick"], p["round"], p["nba_team"], p["nba_logo_url"], p["traded_from"], p["player"],
                           p["position"], p["school"], p["college_team"], p["height"], p["weight"], p["class_label"], p["age"],
                           json.dumps(p["stats"]), p["source_url"], updated, fetched_at) for p in picks])
                connection.commit()
    finally:
        connection.close()


if __name__ == "__main__":
    main()
