"""School and coach NCAA tournament history, as it stood before a given season.

Source: Sports Reference's season coaches pages
(https://www.sports-reference.com/cbb/seasons/men/{year}-coaches.html), one per
season. Each row is a coach-school season with that season's NCAA result and the
coach's career tournament counts through the season. Schools and coaches are
keyed by their Sports Reference URL slugs, which stay fixed when display names
change ("North Carolina" became "UNC"). Everything here is point-in-time: the
history for season N uses only seasons before N, so it can be backtested.
"""
import math
import re

from bs4 import BeautifulSoup, Comment

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS coach_seasons (
    season TEXT NOT NULL, school_slug TEXT NOT NULL, school TEXT NOT NULL,
    coach_slug TEXT NOT NULL, coach TEXT NOT NULL, since TEXT, games INTEGER NOT NULL,
    ncaa_result TEXT, ncaa_wins INTEGER,
    career_ncaa INTEGER NOT NULL, career_sweet_16 INTEGER NOT NULL,
    career_final_four INTEGER NOT NULL, career_titles INTEGER NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (season, school_slug, coach_slug)
);
"""

# Tournament games won by how far a team went. From 2011 to 2015 the NCAA called the
# First Four the "First Round" and the round of 64 the "Second Round".
_WINS = {"Lost Opening Round": 0, "Lost First Four": 0, "Lost First Round": 0, "Lost Second Round": 1,
         "Lost Regional Semifinal": 2, "Lost Regional Final": 3, "Lost National Semifinal": 4,
         "Lost National Final": 5, "Won National Final": 6}
_WINS_2011_2015 = {**_WINS, "Lost Second Round": 0, "Lost Third Round": 1}

# A tournament win counts half as much every this many years.
HALF_LIFE_YEARS = 8


def tournament_wins(result, end_year):
    """Games won in the main bracket for a coaches-page result, or None if the team missed the tournament."""
    if not result:
        return None
    table = _WINS_2011_2015 if 2011 <= end_year <= 2015 else _WINS
    if result not in table:
        raise ValueError(f"Unknown NCAA tournament result {result!r} in {end_year}")
    return table[result]


def season_label(end_year):
    return f"{end_year - 1}-{str(end_year)[-2:]}"


def end_year_of(season):
    return int(season[:4]) + 1


def _table(html):
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", id="coaches")
    if table is None:
        for comment in soup.find_all(string=lambda value: isinstance(value, Comment)):
            if 'id="coaches"' in comment:
                table = BeautifulSoup(comment, "html.parser").find("table", id="coaches")
                break
    if table is None:
        raise ValueError("Missing coaches table; existing data was not replaced")
    return table


def _count(text):
    return int(text) if text and text.isdigit() else 0


def parse_coaches(html, end_year, min_rows=200):
    """One dict per coach-school row of a season coaches page."""
    rows = []
    for tr in _table(html).select("tbody tr"):
        if "thead" in (tr.get("class") or []):
            continue
        cells = {cell.get("data-stat"): cell for cell in tr.find_all(["th", "td"])}
        text = {key: cell.get_text(strip=True) for key, cell in cells.items()}
        coach_link, school_link = (cells.get(key) and cells[key].find("a") for key in ("coach", "school"))
        if not text.get("coach") or not coach_link or not school_link:
            continue
        coach_slug = re.search(r"/coaches/([^/.]+)", coach_link["href"])
        school_slug = re.search(r"/schools/([^/]+)/", school_link["href"])
        if not coach_slug or not school_slug:
            continue
        result = text.get("ncaa_seas") or None
        rows.append({"season": season_label(end_year), "school_slug": school_slug.group(1), "school": text["school"].replace("–", "-"),
                     "coach_slug": coach_slug.group(1), "coach": text["coach"], "since": text.get("since") or None,
                     "games": _count(text.get("wins_seas")) + _count(text.get("losses_seas")),
                     "ncaa_result": result, "ncaa_wins": tournament_wins(result, end_year),
                     "career_ncaa": _count(text.get("ncaa_car")), "career_sweet_16": _count(text.get("sw16_car")),
                     "career_final_four": _count(text.get("ff_car")), "career_titles": _count(text.get("champ_car"))})
    if len(rows) < min_rows:
        raise ValueError(f"Only {len(rows)} coaches parsed for {end_year}; existing data was not replaced")
    return rows


def _results(records):
    """{school_slug: [(end_year, wins)]} for every tournament appearance, one per school-season."""
    seen, out = set(), {}
    for row in records:
        if row["ncaa_wins"] is None or (row["season"], row["school_slug"]) in seen:
            continue
        seen.add((row["season"], row["school_slug"]))
        out.setdefault(row["school_slug"], []).append((end_year_of(row["season"]), row["ncaa_wins"]))
    return out


def school_history(records, end_year, half_life=HALF_LIFE_YEARS):
    """Every school's tournament record before `end_year`'s season.

    `weighted_wins` is the feature: tournament wins, each worth half as much
    every `half_life` years, so a title last spring outweighs one from 1990.
    """
    out = {}
    for slug, results in _results(records).items():
        past = [(year, wins) for year, wins in results if year < end_year]
        if not past:
            continue
        recent = [(year, wins) for year, wins in past if year >= end_year - 10]
        out[slug] = {"weighted_wins": round(sum(wins * 0.5 ** ((end_year - 1 - year) / half_life) for year, wins in past), 3),
                     "appearances_10": len(recent), "wins_10": sum(wins for _, wins in recent),
                     "final_fours": sum(wins >= 4 for _, wins in past), "titles": sum(wins == 6 for _, wins in past),
                     "last_appearance": max(year for year, _ in past), "since": min(year for year, _ in results)}
    return out


def coach_history(records, end_year):
    """Each school's coach of record in `end_year`'s season and that coach's tournament record before it.

    Career counts on the page include the season itself, so its own result is
    taken back out. Tournament wins are summed from the seasons on file.
    """
    season = season_label(end_year)
    current = {}
    for row in records:
        if row["season"] == season and row["games"] >= current.get(row["school_slug"], {"games": -1})["games"]:
            current[row["school_slug"]] = row
    wins_by_coach = {}
    for row in records:
        if row["ncaa_wins"] is not None and end_year_of(row["season"]) < end_year:
            wins_by_coach.setdefault(row["coach_slug"], {})[row["season"]] = row["ncaa_wins"]
    out = {}
    for slug, row in current.items():
        made = row["ncaa_wins"]
        since = int(row["since"][:4]) + 1 if row["since"] and row["since"][:4].isdigit() else end_year
        out[slug] = {"coach": row["coach"], "coach_slug": row["coach_slug"], "seasons_at_school": max(0, end_year - since),
                     "appearances": row["career_ncaa"] - (made is not None),
                     "sweet_16s": row["career_sweet_16"] - (made is not None and made >= 2),
                     "final_fours": row["career_final_four"] - (made is not None and made >= 4),
                     "titles": row["career_titles"] - (made == 6),
                     "tournament_wins": sum(wins_by_coach.get(row["coach_slug"], {}).values())}
    return out


def team_history(records, end_year, resolve):
    """{site team: {"school": ..., "coach": ...}} for `end_year`'s season, using `resolve` to map Sports Reference names.

    Schools are found through the season's own coaches page, or the latest one stored.
    """
    seasons = sorted({row["season"] for row in records if end_year_of(row["season"]) <= end_year})
    if not seasons:
        return {}
    latest = season_label(end_year) if season_label(end_year) in seasons else seasons[-1]
    schools = school_history(records, end_year)
    coaches = coach_history(records, end_year_of(latest))
    out = {}
    for row in records:
        if row["season"] == latest:
            out.setdefault(resolve(row["school"]), {"school": schools.get(row["school_slug"], {"weighted_wins": 0.0}),
                                                    "coach": coaches.get(row["school_slug"])})
    return out


def history_margin(weighted_wins_a, weighted_wins_b, points_per_win):
    """Points added to A's projected margin for the gap in weighted tournament wins."""
    if not points_per_win or not math.isfinite(points_per_win):
        return 0.0
    return points_per_win * ((weighted_wins_a or 0.0) - (weighted_wins_b or 0.0))
