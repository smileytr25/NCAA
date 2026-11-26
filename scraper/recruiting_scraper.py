"""Import recruiting rankings (ESPN SC Next 300 and class rankings) and an NBA mock draft (Tankathon).

ESPN data comes from its JSON APIs; www.espn.com pages refuse automated clients
from cloud hosts. Each source is replaced only after it parses into a complete,
plausible set, and one failing source never blocks the others, so a layout
change or refused request never clears what is already stored.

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

CORE_URL = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball"
STORY_URL = "https://content.core.api.espn.com/v1/sports/news/{story_id}"
SEARCH_URL = "https://site.web.api.espn.com/apis/search/v2"
TEAMS_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/teams?limit=1000"
MOCK_DRAFT_URL = "https://www.tankathon.com/mock_draft"
RATE_LIMITER = RateLimiter(max_requests=40, window_seconds=60)

# Tankathon logo codes that differ from ESPN's NBA logo codes.
NBA_LOGO_CODES = {"uta": "utah", "was": "wsh"}


def session():
    client = requests.Session()
    client.headers["User-Agent"] = "Courtside recruiting importer/1.0"
    client.mount("https://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504], respect_retry_after_header=True)))
    return client


class SourceError(RuntimeError):
    """A source answered with something other than the data it normally serves."""


def fetch(client, url, **params):
    RATE_LIMITER.acquire()
    response = client.get(url, params=params or None, timeout=30)
    response.encoding = "utf-8"
    if response.status_code >= 400:
        raise SourceError(f"{response.status_code} from {response.url}: {describe(response.text)}")
    return response.text


def fetch_json(client, url, **params):
    text = fetch(client, url, **params)
    try:
        return json.loads(text)
    except ValueError as error:
        raise SourceError(f"Expected JSON from {url}: {describe(text)}") from error


def describe(text):
    """A short fingerprint of an unexpected response, for the job log."""
    title = re.search(r"<title[^>]*>(.*?)</title>", text or "", re.S | re.I)
    return f"{len(text or '')} bytes" + (f", title {clean(title.group(1))!r}" if title else "") + f", starts {clean((text or '')[:160])!r}"


def clean(value):
    return " ".join(html.unescape(value or "").split()) or None


def number(value):
    match = re.search(r"\d+", value or "")
    return int(match.group()) if match else None


def stars_for(grade):
    """ESPN's star tiers by scout grade: 90+ five, 80s four, 70s three, 60s two."""
    return None if grade is None else 5 if grade >= 90 else 4 if grade >= 80 else 3 if grade >= 70 else 2 if grade >= 60 else None


def team_id(ref):
    match = re.search(r"/teams/(\d+)", ref or "")
    return match.group(1) if match else None


def parse_recruit(item, year):
    """One recruit from ESPN's core API class listing."""
    athlete = item.get("athlete") or {}
    ranks = {attribute.get("name"): int(attribute["value"]) for attribute in item.get("attributes", [])
             if isinstance(attribute.get("value"), (int, float))}
    hometown, school = athlete.get("hometown") or {}, athlete.get("highSchool") or {}
    city, state = hometown.get("city"), hometown.get("stateAbbreviation") or hometown.get("state")
    inches = athlete.get("height")
    # The school a recruit chose carries a status (Verbal, Signed, ...); the others stay "Undecided".
    chosen = [entry for entry in item.get("schools", []) if (entry.get("status") or {}).get("id")]
    chosen = max(chosen, key=lambda entry: entry["status"]["id"]) if chosen else None
    grade = item.get("grade")
    return {
        "class_year": year, "espn_id": str(athlete.get("id")), "national_rank": ranks.get("rank"),
        "position_rank": ranks.get("positionRank"), "region_rank": ranks.get("regionRank"), "state_rank": ranks.get("stateRank"),
        "player": clean(athlete.get("displayName") or athlete.get("fullName")), "position": (athlete.get("position") or {}).get("abbreviation"),
        "hometown": ", ".join(part for part in (city, state) if part) or None, "state": state,
        "high_school": clean(school.get("properName") or school.get("name")),
        "height": f"{int(inches) // 12}'{int(inches) % 12}\"" if inches else None,
        "weight": int(athlete["weight"]) if athlete.get("weight") else None,
        "stars": stars_for(grade), "grade": grade,
        # ESPN's web pages call a verbal commitment "Committed".
        "status": {"Verbal": "Committed"}.get(chosen["status"]["description"], chosen["status"]["description"]) if chosen else None,
        "committed_espn_team_id": team_id(((chosen or {}).get("team") or {}).get("$ref")),
        "source_url": next((link.get("href") for link in athlete.get("links", []) if "playercard" in link.get("rel", [])), None),
    }


def fetch_recruits(client, year):
    players, page = [], 1
    while True:
        payload = fetch_json(client, f"{CORE_URL}/recruiting/{year}/athletes", limit=500, page=page)
        players += [parse_recruit(item, year) for item in payload.get("items", [])]
        if page >= (payload.get("pageCount") or 1):
            break
        page += 1
    players = [player for player in players if player["espn_id"] and player["player"]]
    ranked = sorted(player["national_rank"] for player in players if player["national_rank"])
    if len(ranked) < 90 or ranked[:3] != [1, 2, 3]:
        raise SourceError(f"Class of {year}: expected ESPN's ranked class, found {len(ranked)} ranked of {len(players)} recruits")
    return sorted(players, key=lambda player: (player["national_rank"] is None, player["national_rank"] or 0, player["player"]))


def class_rankings_story(client, year):
    """ESPN's newest men's class rankings story for a class, found through its search API."""
    payload = fetch_json(client, SEARCH_URL, query=f"{year} men's basketball recruiting class rankings", limit=25)
    stories = []
    for group in payload.get("results", []):
        for item in group.get("contents", []):
            url = (item.get("link") or {}).get("web") or ""
            title = item.get("displayName") or item.get("headline") or ""
            if ("/mens-college-basketball/story/" in url and str(year) in url + title
                    and "class-rankings" in url and "women" not in url + title.lower()):
                stories.append((item.get("date") or "", url))
    return max(stories)[1] if stories else None


def fetch_story(client, url):
    """A story's body HTML through ESPN's content API (the web page refuses cloud hosts)."""
    story_id = re.search(r"/id/(\d+)", url).group(1)
    headlines = fetch_json(client, STORY_URL.format(story_id=story_id)).get("headlines") or []
    if not headlines or not headlines[0].get("story"):
        raise SourceError(f"Story {story_id} came back without a body")
    return headlines[0]["story"]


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
        raise SourceError(f"Class of {year}: could not read the class rankings ({len(ranks)} teams)")
    return ranks


def team_lookup(client, connection, season):
    """ESPN team id -> the site's team name (or ESPN's name when the team is not Division I here)."""
    teams = fetch_json(client, TEAMS_URL)["sports"][0]["leagues"][0]["teams"]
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
        raise SourceError(f"Mock draft: no pick table ({describe(page)})")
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
        raise SourceError(f"Mock draft: expected at least a full first round, parsed {len(picks)} picks")
    title = clean(soup.title.get_text()) if soup.title else ""
    draft_year = number(re.search(r"(20\d\d) NBA Mock Draft", title).group(1)) if re.search(r"(20\d\d) NBA Mock Draft", title) else None
    return picks, (updated["datetime"] if updated else None), draft_year


def import_recruits(client, connection, teams, year, fetched_at, dry_run):
    players = fetch_recruits(client, year)
    for player in players:
        team = teams.get(player["committed_espn_team_id"] or "", {})
        player["committed_team"], player["committed_logo_url"] = team.get("team"), team.get("logo_url")
    if not dry_run:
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
        connection.commit()
    ranked = sum(1 for p in players if p["national_rank"])
    return f"{len(players)} recruits ({ranked} ranked, {sum(bool(p['committed_team']) for p in players)} committed)"


def import_class_ranks(client, connection, teams, year, fetched_at, dry_run):
    story = class_rankings_story(client, year)
    if not story:
        raise SourceError(f"No ESPN class rankings story found for {year}")
    ranks = parse_class_rankings(fetch_story(client, story), year)
    for row in ranks:
        team = teams.get(row["espn_team_id"], {})
        row.update(team=team.get("team") or row["espn_team_name"], logo_url=team.get("logo_url"), source_url=story)
    if not dry_run:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM recruiting_class_ranks WHERE class_year = %s", (year,))
            cursor.executemany("""
                INSERT INTO recruiting_class_ranks (class_year, rank, team, espn_team_id, logo_url, source, source_url, fetched_at)
                VALUES (%s, %s, %s, %s, %s, 'espn', %s, %s)
            """, [(r["class_year"], r["rank"], r["team"], r["espn_team_id"], r["logo_url"], r["source_url"], fetched_at) for r in ranks])
        connection.commit()
    return f"{len(ranks)} ranked classes"


def import_mock_draft(client, connection, resolve_team, fetched_at, dry_run):
    picks, updated, draft_year = parse_mock_draft(fetch(client, MOCK_DRAFT_URL))
    for pick in picks:
        pick["college_team"] = resolve_team(pick["school"])
    if not dry_run:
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
    return f"{draft_year or ''} draft, {len(picks)} picks, {sum(bool(p['college_team']) for p in picks)} from Division I teams (updated {updated or 'unknown'})"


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
            sources = [*((f"Class of {year} recruits", lambda year=year: import_recruits(client, connection, teams, year, fetched_at, args.dry_run)) for year in classes),
                       *((f"Class of {year} team rankings", lambda year=year: import_class_ranks(client, connection, teams, year, fetched_at, args.dry_run)) for year in classes),
                       ("NBA mock draft", lambda: import_mock_draft(client, connection, resolve_team, fetched_at, args.dry_run))]
            failures = []
            for name, run in sources:
                try:
                    print(f"{name}: {run()}", flush=True)
                except (SourceError, requests.RequestException, ValueError, KeyError) as error:
                    connection.rollback()
                    failures.append(name)
                    # A GitHub annotation, so a skipped source is visible on the run page.
                    print(f"::warning title={name} not updated::{error}", flush=True)
            if failures:
                print(f"Kept the stored data for: {', '.join(failures)}", flush=True)
            if len(failures) == len(sources):
                raise SystemExit("Every recruiting source failed; nothing was updated.")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
