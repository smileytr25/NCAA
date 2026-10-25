"""Roster schema and Sports Reference player photo identifiers."""

import os
import re


PHOTO_BASE_URL = os.getenv(
    "PLAYER_PHOTO_BASE_URL",
    "https://www.sports-reference.com/req/202512231/cbb/images/players/",
).rstrip("/")

ROSTER_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS team_season_roster (
    season VARCHAR NOT NULL,
    team VARCHAR NOT NULL,
    player VARCHAR NOT NULL,
    player_id VARCHAR NOT NULL,
    jersey_number VARCHAR,
    class_year VARCHAR,
    height VARCHAR,
    weight INT,
    PRIMARY KEY (season, team, player_id)
);
CREATE INDEX IF NOT EXISTS team_season_roster_player_lookup
    ON team_season_roster (player, team, season DESC);
"""


def photo_url(player_id):
    """Preserve the source ID, including suffixes and numeric disambiguators."""
    if not re.fullmatch(r"[a-z0-9-]+", player_id):
        raise ValueError(f"Invalid Sports Reference player ID: {player_id!r}")
    return f"{PHOTO_BASE_URL}/{player_id}.jpg"
