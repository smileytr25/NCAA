"""Recruiting rankings storage and roster matching."""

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
