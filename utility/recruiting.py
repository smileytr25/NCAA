"""Recruiting rankings storage, class rankings, and roster matching."""
import math

from utility.player_identity import identity_key

RECRUITING_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS recruits (
    class_year INTEGER NOT NULL,
    espn_id TEXT NOT NULL,
    national_rank INTEGER,
    position_rank INTEGER,
    region_rank INTEGER,
    state_rank INTEGER,
    player TEXT NOT NULL,
    position TEXT,
    hometown TEXT,
    state TEXT,
    high_school TEXT,
    height TEXT,
    weight INTEGER,
    stars INTEGER,
    grade INTEGER,
    status TEXT,
    committed_espn_team_id TEXT,
    committed_team TEXT,
    committed_logo_url TEXT,
    source TEXT NOT NULL,
    source_url TEXT,
    fetched_at TEXT,
    PRIMARY KEY (class_year, espn_id)
);
CREATE TABLE IF NOT EXISTS recruiting_class_ranks (
    class_year INTEGER NOT NULL,
    rank INTEGER NOT NULL,
    team TEXT NOT NULL,
    espn_team_id TEXT,
    logo_url TEXT,
    source TEXT NOT NULL,
    source_url TEXT,
    fetched_at TEXT,
    PRIMARY KEY (class_year, team)
);
CREATE TABLE IF NOT EXISTS nba_mock_draft (
    source TEXT NOT NULL,
    draft_year INTEGER,
    pick INTEGER NOT NULL,
    round INTEGER,
    nba_team TEXT,
    nba_logo_url TEXT,
    traded_from TEXT,
    player TEXT NOT NULL,
    position TEXT,
    school TEXT,
    college_team TEXT,
    height TEXT,
    weight INTEGER,
    class_label TEXT,
    age REAL,
    stats TEXT,
    source_url TEXT,
    source_updated_at TEXT,
    fetched_at TEXT,
    PRIMARY KEY (source, pick)
);
"""


# Team class points, in the spirit of 247Sports' composite team rankings: each
# commit is worth more the higher ESPN grades him, and every additional commit
# counts for less (a Gaussian falloff), so a few elite recruits outscore a
# large class of lower-rated ones. Grades run 60-100; ungraded commits add nothing.
GRADE_BASELINE = 70
POINTS_PER_GRADE = 10
DEPTH_FALLOFF = 4


def recruit_points(grade):
    return max(0, (grade or 0) - GRADE_BASELINE) * POINTS_PER_GRADE


def rank_classes(recruits, conference_of):
    """National and conference class rankings from committed recruits.

    `conference_of(team)` returns a team's conference or None. Returns teams
    with at least one graded commit, best class first; equal points share a rank.
    """
    by_team = {}
    for recruit in recruits:
        if recruit.get("committed_team"):
            by_team.setdefault(recruit["committed_team"], []).append(recruit)
    teams = []
    for team, commits in by_team.items():
        commits.sort(key=lambda row: (-(row.get("grade") or 0), row.get("national_rank") or 10**6, row.get("player") or ""))
        points = sum(recruit_points(row.get("grade")) * math.exp(-(index / DEPTH_FALLOFF) ** 2) for index, row in enumerate(commits))
        if points > 0:
            teams.append({"team": team, "conference": conference_of(team), "points": round(points, 1), "commits": commits})
    teams.sort(key=lambda row: (-row["points"], row["team"]))
    _assign_ranks(teams, "rank")
    by_conference = {}
    for row in teams:
        if row["conference"]:
            by_conference.setdefault(row["conference"], []).append(row)
    for rows in by_conference.values():
        _assign_ranks(rows, "conference_rank")
    for row in teams:
        row.setdefault("conference_rank", None)
        row["conference_teams"] = len(by_conference.get(row["conference"], [])) or None
    return teams


def _assign_ranks(rows, key):
    for index, row in enumerate(rows):
        row[key] = rows[index - 1][key] if index and rows[index - 1]["points"] == row["points"] else index + 1


def freshman_class_year(season):
    """High school class that enrolls as freshmen in a season ("2026-27" -> 2026)."""
    return int(season[:4])


def match_recruits(players, recruits, team_matches):
    """Attach recruiting ranks to roster players.

    A recruit matches on name and committed team; a name alone is enough only
    when exactly one recruit in the class carries it (commitments can change
    after the ranking source last updated).
    """
    by_name = {}
    for recruit in recruits:
        by_name.setdefault(identity_key(recruit["player"]), []).append(recruit)
    for player in players:
        candidates = by_name.get(identity_key(player["player"]), [])
        committed = [row for row in candidates if row.get("committed_team") and team_matches(row["committed_team"])]
        match = committed[0] if len(committed) == 1 else candidates[0] if len(candidates) == 1 else None
        player["recruiting"] = None if match is None else {key: match.get(key) for key in (
            "class_year", "national_rank", "position_rank", "state_rank", "region_rank",
            "position", "state", "stars", "grade", "hometown", "high_school")}
    return players


SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}


def _name_key(name):
    return tuple(part for part in identity_key(name) if part not in SUFFIXES)


def attach_roster_photos(recruits, roster, photo_url):
    """Give enrolled recruits their roster photo.

    Suffixes are ignored ("Jordan Smith" is "Jordan Smith Jr" on a roster). On
    the committed team the full name matches first, then a unique last name with
    the same first initial ("Babatunde" listed as "Baba"). Elsewhere a name must
    appear on exactly one roster, since some players end up somewhere other than
    their commitment.
    """
    by_team, by_name, by_initial = {}, {}, {}
    for row in roster:
        key = _name_key(row["player"])
        if not key:
            continue
        by_team.setdefault((row["team"], key), set()).add(row["player_id"])
        by_name.setdefault(key, set()).add(row["player_id"])
        by_initial.setdefault((row["team"], key[-1]), []).append((key[0][0], row["player_id"]))
    for recruit in recruits:
        key, team = _name_key(recruit["player"]), recruit.get("committed_team")
        ids = by_team.get((team, key)) or set()
        if not ids and key:
            same_last = by_initial.get((team, key[-1]), [])
            if len(same_last) == 1 and same_last[0][0] == key[0][0]:
                ids = {same_last[0][1]}
        ids = ids or by_name.get(key, set())
        recruit["photo_url"] = photo_url(next(iter(ids))) if len(ids) == 1 else None
    return recruits
