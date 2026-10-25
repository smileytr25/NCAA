from enum import CONFORM
from operator import is_
import psycopg2
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal
import math

from flask import Flask, request, jsonify, Response
from flask_cors import CORS 
from botocore.exceptions import BotoCoreError, ClientError
from psycopg2.extras import RealDictCursor
import pandas as pd 
import numpy as np 
import requests
from bs4 import BeautifulSoup
from io import StringIO
import matplotlib.pyplot as plt 
import os 
import pickle 
import json 
from datetime import datetime 
import time 
from pathlib import Path 
import joblib 
from scipy.interpolate import interp1d 
from selenium import webdriver 
from selenium.webdriver.chrome.options import Options 
from selenium.webdriver.chrome.service import Service 
from selenium.webdriver.common.by import By 
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from utility.db import get_db_connection
from utility.util import get_season
from utility.rosters import PHOTO_BASE_URL
from utility.season_transition import STAT_LABELS, build_transition, previous_season
from utility.conference_standings import (
    get_conference_standings,
    get_conference_tournament_champ,
)

from utility.top25 import get_top_25
from utility.per_game_stats import (
    get_player_pg_stats,
    get_players_pg_stats,
    get_team_player_pg_stat_leaders,
    get_team_player_pg_stat_rank,
    get_conference_player_pg_stat_leaders,
    get_conference_player_pg_stat_rank,
    get_national_player_pg_stat_leaders,
    get_national_player_pg_stat_rank,
    get_team_pg_stats,
    get_teams_pg_stats,
    get_conference_team_pg_stat_leaders,
    get_conference_team_pg_stat_rank,
    get_national_team_pg_stat_leaders,
    get_national_team_pg_stat_rank,
)

from utility.team_ratings import (
    compute_all_team_ratings,
    get_team_sos,
    get_national_sos_rankings,
)

from utility.bracketology import show_bracketology
from modeling.model_development import build_features
from modeling.model_prediction import predict_team_points
from modeling.game_prediction import (
    build_pregame_features,
    get_team_pts_prediction,
    get_or_create_prediction,
    get_or_create_metrics,
    store_metrics,
    matchup_distribution_metrics,
)

conn = get_db_connection()

print("Loading data...")

players_box_df = pd.read_sql("SELECT * FROM players_box_w_conferences", conn)
matchups_df = pd.read_sql("SELECT * FROM matchups_w_conferences", conn)
conferences_df = pd.read_sql("""
    SELECT * FROM conferences
    WHERE season = COALESCE(
        (SELECT season FROM games ORDER BY date DESC LIMIT 1),
        (SELECT MAX(season) FROM conferences)
    )
""", conn)
ap_poll = pd.read_sql("SELECT * FROM current_ap", conn)
logo_images_df = pd.read_sql("SELECT * FROM logo_images", conn)
schedule_df = pd.read_sql("SELECT * FROM schedule", conn)
games_df = pd.read_sql("SELECT * FROM games", conn)
net_rankings_df = pd.read_sql("SELECT * FROM net_rankings", conn)
kenpom_rankings_df = pd.read_sql("SELECT * FROM kenpom_rankings", conn)
team_ratings_df = pd.read_sql("SELECT * FROM team_ratings", conn)
conference_tournament_winners = pd.read_sql("SELECT * FROM conference_tournament_winners", conn)

print("Data loading complete...")

conferences = conferences_df.conference.unique().tolist()
players_box_df = players_box_df[players_box_df.player != 'School Totals']

if team_ratings_df.empty:
    team_ratings = {}
else:
    latest_ratings = team_ratings_df.sort_values("ranking_date").drop_duplicates("team", keep="last")
    team_ratings = {
        row.team: {
            "AdjO": row.adjoff,
            "AdjD": row.adjdef,
            "Pyth": row.adjpythagorean,
        }
        for row in latest_ratings.itertuples()
    }

app = Flask(__name__)
CORS(app)
@app.route("/players/all_player_names", methods=["GET"])
def all_players():
    d1_teams = conferences_df[conferences_df.conference != "Not D1"]["team"].unique()
    players = list(players_box_df[players_box_df.team.isin(d1_teams)].drop_duplicates(["player", "team"]).apply(lambda x: f"{x['player']}{x['team']}", axis=1))
    return jsonify({"players": players})

@app.route("/players/team_players", methods=["GET"])
def team_players():
    team = request.args.get("team")
    players = list(players_box_df[players_box_df.conference.ne("Not D1") & players_box_df.team.eq(team)]["player"].unique())
    return jsonify({"players": players})


@app.route("/teams/all_team_names", methods=["GET"])
def all_teams():
    return jsonify({"teams": sorted(players_box_df["team"].dropna().unique().tolist())})


@app.route("/conferences/all_conference_names", methods=["GET"])
def all_conferences():
    return jsonify({"conferences": sorted(conferences)})


@app.route("/teams/all_team_conferences", methods=["GET"])
def team_conferences():
    result = conferences_df[["team", "conference"]].drop_duplicates().to_dict("records")
    return jsonify({"teams": result})


@app.route("/teams/team_image", methods=["GET"])
def team_image():
    team = request.args.get("team")
    rows = logo_images_df[logo_images_df["name"].eq(team)]
    return jsonify(rows.to_dict("records"))


@app.route("/pg_stats/player_pg_stats", methods=["GET"])
def player_pg_stats():
    return jsonify(get_player_pg_stats(
        request.args.get("player"), players_box_df, request.args.get("team")
    ).to_dict("records"))


@app.route("/pg_stats/players_pg_stats", methods=["GET"])
def players_pg_stats():
    players = request.args.getlist("player")
    return jsonify(get_players_pg_stats(players, players_box_df).to_dict("records"))


@app.route("/pg_stats/team_pg_stats", methods=["GET"])
def team_pg_stats():
    return jsonify(get_team_pg_stats(request.args["team"], matchups_df).to_dict("records"))


@app.route("/pg_stats/teams_pg_stats", methods=["GET"])
def teams_pg_stats():
    teams = request.args.getlist("team")
    return jsonify(get_teams_pg_stats(teams, matchups_df).to_dict("records"))


@app.route("/pg_stats/conference_player_pg_leaders", methods=["GET"])
def conference_player_leaders():
    result = get_conference_player_pg_stat_leaders(
        request.args["conference"], request.args["stat"], players_box_df, conferences,
        int(request.args.get("n", 25)),
    )
    return jsonify(result.to_dict("records"))


@app.route("/pg_stats/national_player_pg_leaders", methods=["GET"])
def national_player_leaders():
    result = get_national_player_pg_stat_leaders(
        request.args["stat"], players_box_df, int(request.args.get("n", 25))
    )
    return jsonify(result.to_dict("records"))


@app.route("/pg_stats/conference_team_pg_leaders", methods=["GET"])
def conference_team_leaders():
    result = get_conference_team_pg_stat_leaders(
        request.args["conference"], request.args["stat"], matchups_df, conferences,
        int(request.args.get("n", 25)),
    )
    return jsonify(result.to_dict("records"))


@app.route("/pg_stats/national_team_pg_leaders", methods=["GET"])
def national_team_leaders():
    result = get_national_team_pg_stat_leaders(
        request.args["stat"], matchups_df, int(request.args.get("n", 25))
    )
    return jsonify(result.to_dict("records"))


@app.route("/pg_stats/national_player_pg_rank", methods=["GET"])
def national_player_rank():
    return jsonify(get_national_player_pg_stat_rank(
        request.args["stat"], request.args["player"], players_box_df
    ))


@app.route("/pg_stats/conference_player_pg_rank", methods=["GET"])
def conference_player_rank():
    return jsonify(get_conference_player_pg_stat_rank(
        players_box_df, request.args["conference"], request.args["stat"], request.args["player"]
    ))


@app.route("/pg_stats/team_player_pg_rank", methods=["GET"])
def team_player_rank():
    return jsonify(get_team_player_pg_stat_rank(
        request.args["team"], request.args["stat"], request.args["player"], players_box_df
    ))


@app.route("/pg_stats/national_team_pg_rank", methods=["GET"])
def national_team_rank():
    return jsonify(get_national_team_pg_stat_rank(
        request.args["stat"], request.args["team"], matchups_df
    ))


@app.route("/pg_stats/conference_team_pg_rank", methods=["GET"])
def conference_team_rank():
    return jsonify(get_conference_team_pg_stat_rank(
        request.args["conference"], request.args["team"], request.args["stat"], matchups_df
    ))


@app.route("/rankings/top_25", methods=["GET"])
def top_25():
    return jsonify(get_top_25(ap_poll, conferences_df, matchups_df).to_dict("records"))


@app.route("/players/player_photos", methods=["GET"])
def player_photos():
    player = request.args.get("player")
    team = request.args.get("team")
    if player and not team:
        return jsonify({"error": "team is required when looking up a player photo"}), 400
    season = request.args.get("season") or get_season(_as_of_arg() or date.today())
    if len(season) != 7 or not season[:4].isdigit() or season[4] != "-" or not season[5:].isdigit():
        return jsonify({"error": "season must use YYYY-YY format"}), 400
    rows = _query(f"""
        WITH candidates AS (
            SELECT player, team FROM team_season_roster WHERE season <= %s
            UNION
            SELECT player, team FROM player_photos WHERE season <= %s
        )
        SELECT p.player, p.team,
               {_player_photo_sql('p.player', 'p.team', "'" + season + "'")} AS photo_url
        FROM candidates p CROSS JOIN (SELECT %s::text AS team) requested
        WHERE (%s IS NULL OR p.player = %s)
          AND (%s IS NULL OR {_conference_team_match_sql('p', 'requested.team')})
    """,
        (season, season, team, player, player, team))
    return jsonify(rows)


@app.route("/games/todays_games", methods=["GET"])
def todays_games():
    target = request.args.get("date", pd.Timestamp.now().date().isoformat())
    rows = schedule_df[schedule_df.date.astype(str).eq(target)]
    return jsonify(rows.to_dict("records"))


@app.route("/games/game_results", methods=["GET"])
def game_results():
    target = request.args.get("date")

    if not target:
        return jsonify({"error": "date is required in YYYY-MM-DD format"}), 400

    try:
        datetime.strptime(target, "%Y-%m-%d")
    except ValueError:
        return jsonify({"error": "date must use YYYY-MM-DD format"}), 400

    rows = games_df[games_df.date.astype(str).eq(target)]
    records = rows.astype(object).where(pd.notna(rows), None).to_dict("records")
    return jsonify(records)

@app.route("/games/box_scores", methods=["GET"])
def box_scores():
    target = request.args.get("date")

    if not target:
        return jsonify({"error": "date is required in YYYY-MM-DD format"}), 400
    
    try:
        datetime.strptime(target, "%Y-%m-%d")
    except ValueError:
        return jsonify({"error": "date must use YYYY-MM-DD format"}), 400

    rows = players_box_df[players_box_df.date.astype(str).eq(target)]
    records = rows.astype(object).where(pd.notna(rows), None).to_dict("records")
    return jsonify(records)

@app.route("/games/date_range", methods=["GET"])
def games_date_range():
    dates = pd.to_datetime(games_df["date"], errors="coerce").dropna()
    if dates.empty:
        return jsonify({"min_date": None, "max_date": None})

    return jsonify({
        "min_date": dates.min().date().isoformat(),
        "max_date": dates.max().date().isoformat(),
    })


@app.route("/games/recent_games", methods=["GET"])
def recent_games():
    n = int(request.args.get("n", 10))
    rows = schedule_df.sort_values("date", ascending=False).head(n)
    return jsonify(rows.to_dict("records"))


@app.route("/pg_stats/team_player_stat_leaders", methods=["GET"])
def team_player_leaders():
    result = get_team_player_pg_stat_leaders(
        request.args["team"], request.args["stat"], players_box_df,
        int(request.args.get("n", 25)),
    )
    return jsonify(result.to_dict("records"))


@app.route("/rankings/net_rankings", methods=["GET"])
def net_rankings():
    result = net_rankings_df.copy()
    if request.args.get("season"):
        result = result[result.season.eq(request.args["season"])]
    if request.args.get("ranking_date"):
        result = result[result.ranking_date.astype(str).eq(request.args["ranking_date"])]
    else:
        result = result[result.ranking_date.eq(result.ranking_date.max())]
    return jsonify(result.sort_values("net_rank").to_dict("records"))


@app.route("/rankings/kenpom_rankings", methods=["GET"])
def kenpom_rankings():
    result = kenpom_rankings_df
    result = result[result.ranking_date.eq(result.ranking_date.max())]
    return jsonify(result.sort_values("kenpom_rank").to_dict("records"))


@app.route("/standings/conference_standings", methods=["GET"])
def conference_standings():
    result = get_conference_standings(
        matchups_df, ap_poll, request.args["conference"], conferences
    )
    return jsonify(result.to_dict("records"))


@app.route("/ratings/team_sos", methods=["GET"])
def team_sos():
    return jsonify({"SOS": get_team_sos(request.args["team"], team_ratings, matchups_df)})


@app.route("/ratings/national_sos_rankings", methods=["GET"])
def national_sos_rankings():
    result = get_national_sos_rankings(
        team_ratings, matchups_df, int(request.args.get("n", 25)),
        int(request.args.get("top_n_net", 50)), request.args.get("sort_by", "SOS"),
    )
    return jsonify(result.to_dict("records"))

@app.route("/bracketology/update_bracket", methods=["GET"])
def update_bracket():
    field = show_bracketology(
        net_rankings_df, matchups_df, ap_poll, team_ratings,
        conference_tournament_winners,
    )
    return jsonify({"response": 200, "teams": len(field)})


@app.route("/predict/game_points", methods=["GET"])
def game_points():
    result = get_or_create_prediction(
        request.args["team"], request.args["opponent"], request.args["gamedate"],
        request.args["location"], conn, matchups_df, net_rankings_df,
    )
    return jsonify(result)

@app.route("/predict/game_metrics", methods=["POST"])
def game_metrics():
    payload = request.get_json()
    result = payload["game_result"]
    teams = list(result)
    if len(teams) != 2:
        return jsonify({"error": "game_result must contain exactly 2 teams"}), 400
    options = {
        "n_samples": payload.get("n_samples", 20000),
        "sims": payload.get("sims", 200),
        "blowout_margin": payload.get("blowout_margin", 15.0),
    }
    if payload.get("gamedate"):
        cached = get_or_create_metrics(teams[0], teams[1], payload["gamedate"], conn, **options)
        if cached is not None:
            return jsonify(cached)
    metrics = matchup_distribution_metrics(result, **options)
    if payload.get("gamedate"):
        store_metrics(teams[0], teams[1], payload["gamedate"], metrics, conn, **options)
    return jsonify(metrics)


# Modern React platform routes. These were previously held in platform_api.py;
# they live here now so the Flask application has one route module.

def _logo_sql(team_column):
    """Look up a team logo through the canonical aliases stored in Neon."""
    return f"""(
        SELECT li.logo_url FROM logo_images li
        LEFT JOIN name_mappings nm ON nm.mapping_type = 'team' AND nm.source = 'logo'
          AND ((nm.source_name = li.name AND nm.canonical_name = REPLACE({team_column}, '–', '-'))
            OR (nm.canonical_name = li.name AND nm.source_name = REPLACE({team_column}, '–', '-')))
        WHERE li.name = {team_column}
           OR REPLACE(li.name, '–', '-') = REPLACE({team_column}, '–', '-')
           OR nm.source_name IS NOT NULL
        ORDER BY (li.name = {team_column}) DESC,
                 (REPLACE(li.name, '–', '-') = REPLACE({team_column}, '–', '-')) DESC,
                 li.season DESC LIMIT 1
    )"""


def _player_photo_sql(player_column, team_column, season_sql=None):
    """Prefer exact roster IDs; retain existing photo corrections as a fallback."""
    season_sql = season_sql or _season_at_cutoff_sql()
    photo_base = PHOTO_BASE_URL.replace("'", "''")
    return f"""COALESCE((
        SELECT '{photo_base}/' || photo_roster.player_id || '.jpg'
        FROM team_season_roster photo_roster
        WHERE photo_roster.player = {player_column}
          AND photo_roster.season <= {season_sql}
          AND {_conference_team_match_sql('photo_roster', team_column)}
        ORDER BY photo_roster.season DESC, photo_roster.team, photo_roster.player_id LIMIT 1
    ), (
        SELECT pp.photo_url FROM player_photos pp
        WHERE pp.player = {player_column}
          AND pp.season <= {season_sql}
          AND pp.photo_url IS NOT NULL
          AND {_conference_team_match_sql('pp', team_column)}
        ORDER BY pp.season DESC, pp.team LIMIT 1
    ))"""


def _canonical_team_sql(team_column):
    """Resolve common source-name aliases for comparisons between tables."""
    return f"""COALESCE(
        (SELECT nm.canonical_name FROM name_mappings nm
         WHERE nm.mapping_type = 'team' AND nm.source = 'logo'
           AND nm.source_name = REPLACE({team_column}, '–', '-')
         LIMIT 1),
        REPLACE({team_column}, '–', '-')
    )"""


def _conference_team_match_sql(conference_alias, team_column):
    """Match a conference team to a source team through punctuation and aliases."""
    conference_team = f"{conference_alias}.team"
    return f"""(
        REPLACE({conference_team}, '–', '-') = REPLACE({team_column}, '–', '-')
        OR EXISTS (
            SELECT 1 FROM name_mappings nm
            WHERE nm.mapping_type = 'team'
              AND (
                (REPLACE(nm.source_name, '–', '-') = REPLACE({team_column}, '–', '-')
                 AND REPLACE(nm.canonical_name, '–', '-') = REPLACE({conference_team}, '–', '-'))
                OR (REPLACE(nm.canonical_name, '–', '-') = REPLACE({team_column}, '–', '-')
                    AND REPLACE(nm.source_name, '–', '-') = REPLACE({conference_team}, '–', '-'))
              )
        )
    )"""


def _ap_rank_sql(team_column, game_date_column):
    """Find the team's latest AP rank available on or before a game date."""
    canonical_team = _canonical_team_sql(team_column)
    return f"""(
        SELECT a.rank FROM ap_polls a
        WHERE a.poll_id = (
            SELECT p.poll_id FROM ap_polls p
            WHERE p.poll_date::date <= {game_date_column}
            ORDER BY p.poll_date::date DESC, p.poll_id DESC LIMIT 1
        )
          AND COALESCE((SELECT nm.canonical_name FROM name_mappings nm
                        WHERE nm.mapping_type = 'team' AND nm.source = 'ap'
                          AND nm.source_name = a.team LIMIT 1),
                       REPLACE(a.team, '–', '-')) = {canonical_team}
        LIMIT 1
    )"""


def _ap_poll_date_sql(game_date_column):
    return f"""(
        SELECT MAX(a.poll_date)::date FROM ap_polls a
        WHERE a.poll_date::date <= {game_date_column}
    )"""


def _normalize(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value) if value.is_finite() else None
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _normalize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalize(item) for item in value]
    return value


def _query(sql, params=(), one=False):
    with closing(get_db_connection()) as connection:
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(sql, params)
            result = cursor.fetchone() if one else cursor.fetchall()
    return _normalize(dict(result) if one and result else None if one else [dict(row) for row in result])


def _canonicalize_rankings(rows, source="net"):
    if not rows:
        return rows
    directory = _query(f"""
        SELECT c.team, {_logo_sql('c.team')} AS logo_url
        FROM conferences c
        WHERE c.season = { _conference_season_sql() }
          AND c.conference <> 'Not D1'
    """)
    canonical = {row["team"]: row["logo_url"] for row in directory}
    aliases = _query("""
        SELECT source_name, canonical_name FROM name_mappings
        WHERE mapping_type = 'team' AND source = %s
    """, (source,))
    mapping = {row["source_name"]: row["canonical_name"] for row in aliases}
    for row in rows:
        raw = row["team"]
        candidates = (raw, mapping.get(raw), raw.removesuffix(" St.") + " State" if raw.endswith(" St.") else None)
        team = next((candidate for candidate in candidates if candidate in canonical), raw)
        row["team"] = team
        if not row.get("logo_url"):
            row["logo_url"] = canonical.get(team)
    return rows


def _date_arg():
    value = request.args.get("date", "")
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _as_of_arg():
    value = request.args.get("as_of", "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _conference_season_sql():
    """Return the conference-membership season for the current timepoint."""
    return "'" + get_season(_as_of_arg() or date.today()) + "'"


def _season_at_cutoff_sql():
    """Return the season represented by the selected point in time."""
    return _conference_season_sql()


def _as_of_sql():
    value = _as_of_arg()
    return f"DATE '{value.isoformat()}'" if value else "(SELECT MAX(date) FROM games)"


@app.get("/api/timepoints")
def timepoints():
    rows = _query("""
        WITH points AS (
            SELECT date FROM games WHERE date IS NOT NULL
            UNION
            SELECT date FROM schedule WHERE date IS NOT NULL
            UNION
            SELECT poll_date::date FROM ap_polls WHERE poll_date IS NOT NULL
            UNION
            SELECT ranking_date FROM net_rankings WHERE ranking_date IS NOT NULL
            UNION
            SELECT ranking_date FROM kenpom_rankings WHERE ranking_date IS NOT NULL
        )
        SELECT date FROM points WHERE date IS NOT NULL ORDER BY date DESC
    """)
    dates = [row["date"].isoformat() if hasattr(row["date"], "isoformat") else str(row["date"])[:10] for row in rows]
    latest_result = _query("SELECT MAX(date) AS latest_result_date FROM games", one=True)
    latest_result_date = latest_result["latest_result_date"] if latest_result else None
    seasons = _query("""
        WITH scheduled AS (
            SELECT season FROM schedule WHERE season IS NOT NULL GROUP BY season
        ), results AS (
            SELECT season, MAX(date) AS latest_result_date
            FROM games GROUP BY season
        ), polls AS (
            SELECT season, MIN(poll_date::date) AS first_poll_date
            FROM ap_polls GROUP BY season
        )
        SELECT s.season,
               CASE WHEN r.season IS NOT NULL THEN r.latest_result_date
                    ELSE p.first_poll_date END AS default_date
        FROM scheduled s
        LEFT JOIN results r ON r.season = s.season
        LEFT JOIN polls p ON p.season = s.season
        WHERE r.season IS NOT NULL OR p.season IS NOT NULL
        ORDER BY s.season DESC
    """)
    season_defaults = {
        row["season"]: row["default_date"]
        for row in seasons
        if row["default_date"] is not None
    }
    return jsonify({
        "dates": dates,
        "seasons": list(season_defaults),
        "season_defaults": season_defaults,
        "latest_result_date": latest_result_date,
        "min_date": dates[-1] if dates else None,
        "max_date": dates[0] if dates else None,
    })


@app.get("/api/overview")
def overview():
    as_of = _as_of_arg()
    summary = _query(f"""
        WITH cutoff AS (
            SELECT MAX(date) AS date
            FROM games
            WHERE season = {_conference_season_sql()}
              AND (%s::date IS NULL OR date <= %s::date)
        )
        SELECT cutoff.date AS latest_game_date,
               (SELECT COUNT(*) FROM games
                WHERE season = {_conference_season_sql()} AND date = cutoff.date) AS latest_game_count,
               (SELECT COUNT(DISTINCT team) FROM conferences
                WHERE season = {_conference_season_sql()} AND conference <> 'Not D1') AS team_count,
               (SELECT MAX(source_through_date) FROM net_rankings
                WHERE source_through_date <= cutoff.date) AS net_through_date
        FROM cutoff
    """, (as_of, as_of), one=True)
    top_25 = _query(f"""
        SELECT a.rank, a.team, a.wins, a.losses, a.poll_date AS through_date,
               {_logo_sql('a.team')} AS logo_url
        FROM ap_polls a
        WHERE a.poll_id = (
            SELECT poll_id FROM ap_polls
            WHERE poll_date::date <= COALESCE(%s::date, (SELECT MAX(date) FROM games))
            GROUP BY poll_id, poll_date
            ORDER BY poll_date::date DESC, poll_id DESC LIMIT 1
        )
        ORDER BY a.rank LIMIT 8
    """, (as_of,))
    ranking_label = "AP Top 25"
    if not top_25:
        top_25 = _query(f"""
            SELECT net_rank AS rank, team, wins, losses,
                   {_logo_sql('n.team')} AS logo_url
            FROM net_rankings n
            WHERE ranking_date = (SELECT MAX(ranking_date) FROM net_rankings
                                  WHERE ranking_date <= COALESCE(%s::date, (SELECT MAX(date) FROM games)))
            ORDER BY net_rank LIMIT 8
        """, (as_of,))
        top_25 = _canonicalize_rankings(top_25)
        ranking_label = "NET leaders"
    recent = _query(f"""
        SELECT gameid, date, home_team, away_team, home_points, away_points,
               {_ap_rank_sql('g.home_team', 'g.date')} AS home_rank,
               {_ap_rank_sql('g.away_team', 'g.date')} AS away_rank,
               {_ap_poll_date_sql('g.date')} AS ap_poll_date,
               {_logo_sql('g.home_team')} AS home_logo,
               {_logo_sql('g.away_team')} AS away_logo
        FROM games g
        WHERE g.season = {_conference_season_sql()}
          AND g.date <= COALESCE(%s::date, (SELECT MAX(date) FROM games WHERE season = {_conference_season_sql()}))
        ORDER BY date DESC, gameid DESC LIMIT 6
    """, (as_of,))
    upcoming = _query(f"""
        SELECT s.gameid, s.date,
               s.team AS away_team, s.opponent AS home_team,
               s.team_rank AS away_rank, s.opponent_rank AS home_rank,
               {_logo_sql('s.team')} AS away_logo,
               {_logo_sql('s.opponent')} AS home_logo
        FROM schedule s
        WHERE s.season = {_conference_season_sql()}
          AND s.location = 'away'
          AND s.date > COALESCE(%s::date, CURRENT_DATE)
        ORDER BY s.date, s.gameid
        LIMIT 6
    """, (as_of,))
    return jsonify({"summary": summary, "top_25": top_25, "ranking_label": ranking_label,
                    "ranking_through_date": top_25[0]["through_date"] if top_25 else None,
                    "recent_games": recent, "upcoming_games": upcoming,
                    "season": get_season(as_of or date.today()),
                    "preseason": not bool(summary and summary.get("latest_game_date"))})


@app.get("/api/games/calendar")
def games_calendar():
    return jsonify(_query("""
        SELECT (SELECT MIN(date) FROM games) AS min_date,
               GREATEST((SELECT MAX(date) FROM games), (SELECT MAX(date) FROM schedule)) AS max_date,
               (SELECT MAX(date) FROM games) AS latest_result_date
    """, one=True))


@app.get("/api/games/day")
def games_day():
    target = _date_arg()
    if target is None:
        return jsonify({"error": "date must use YYYY-MM-DD format"}), 400

    games = _query(f"""
        SELECT g.*,
               {_logo_sql('g.home_team')} AS home_logo,
               {_logo_sql('g.away_team')} AS away_logo,
               {_ap_rank_sql('g.home_team', 'g.date')} AS home_rank,
               {_ap_rank_sql('g.away_team', 'g.date')} AS away_rank,
               {_ap_rank_sql('g.home_team', 'g.date')} AS home_ap_rank,
               {_ap_rank_sql('g.away_team', 'g.date')} AS away_ap_rank,
               {_ap_poll_date_sql('g.date')} AS ap_poll_date
        FROM games g WHERE g.date = %s ORDER BY gameid
    """, (target,))
    players = _query(f"""
        SELECT pb.*,
               {_player_photo_sql('pb.player', 'pb.team', "'" + get_season(target) + "'")} AS photo_url
        FROM players_box pb WHERE pb.date = %s AND pb.player <> 'School Totals'
        ORDER BY pts DESC NULLS LAST, player
    """, (target,))
    scheduled = _query(f"""
        SELECT s.gameid, s.date, s.team AS away_team, s.opponent AS home_team,
               s.team_rank AS away_rank, s.opponent_rank AS home_rank,
               {_logo_sql('s.team')} AS away_logo,
               {_logo_sql('s.opponent')} AS home_logo
        FROM schedule s WHERE s.date = %s AND s.location = 'away'
          AND NOT EXISTS (
              SELECT 1 FROM games g
              WHERE g.gameid = s.gameid
                 OR (g.date = s.date
                     AND (
                         {_canonical_team_sql('g.away_team')} = {_canonical_team_sql('s.team')}
                         OR EXISTS (
                             SELECT 1 FROM name_mappings nm
                             WHERE nm.mapping_type = 'team' AND nm.source = 'logo'
                               AND ((nm.source_name = REPLACE(g.away_team, '–', '-')
                                     AND nm.canonical_name = REPLACE(s.team, '–', '-'))
                                 OR (nm.source_name = REPLACE(s.team, '–', '-')
                                     AND nm.canonical_name = REPLACE(g.away_team, '–', '-')))
                         )
                     )
                     AND (
                         {_canonical_team_sql('g.home_team')} = {_canonical_team_sql('s.opponent')}
                         OR EXISTS (
                             SELECT 1 FROM name_mappings nm
                             WHERE nm.mapping_type = 'team' AND nm.source = 'logo'
                               AND ((nm.source_name = REPLACE(g.home_team, '–', '-')
                                     AND nm.canonical_name = REPLACE(s.opponent, '–', '-'))
                                 OR (nm.source_name = REPLACE(s.opponent, '–', '-')
                                     AND nm.canonical_name = REPLACE(g.home_team, '–', '-')))
                         )
                     ))
          )
        ORDER BY s.gameid
    """, (target,))
    return jsonify({"date": target.isoformat(), "games": games, "players": players, "scheduled": scheduled})


@app.get("/api/games/<gameid>")
def game_detail(gameid):
    game = _query(f"""
        SELECT g.*,
               {_logo_sql('g.home_team')} AS home_logo,
               {_logo_sql('g.away_team')} AS away_logo,
               {_ap_rank_sql('g.home_team', 'g.date')} AS home_rank,
               {_ap_rank_sql('g.away_team', 'g.date')} AS away_rank,
               {_ap_rank_sql('g.home_team', 'g.date')} AS home_ap_rank,
               {_ap_rank_sql('g.away_team', 'g.date')} AS away_ap_rank,
               {_ap_poll_date_sql('g.date')} AS ap_poll_date
        FROM games g WHERE g.gameid = %s ORDER BY date DESC LIMIT 1
    """, (gameid,), one=True)
    if game is None:
        return jsonify({"error": "Game not found"}), 404
    records = _query("""
        SELECT sides.team,
               COUNT(g.gameid) FILTER (WHERE g.winner = sides.team) AS wins,
               COUNT(g.gameid) FILTER (WHERE g.winner <> sides.team) AS losses
        FROM (VALUES (%s::text), (%s::text)) AS sides(team)
        LEFT JOIN games g ON g.season = %s AND g.date < %s
          AND (g.home_team = sides.team OR g.away_team = sides.team)
        GROUP BY sides.team
    """, (game["away_team"], game["home_team"], game["season"], game["date"]))
    record_by_team = {row["team"]: {"wins": row["wins"], "losses": row["losses"]} for row in records}
    game["away_record"] = record_by_team.get(game["away_team"])
    game["home_record"] = record_by_team.get(game["home_team"])
    players = _query(f"""
        SELECT pb.*,
               {_player_photo_sql('pb.player', 'pb.team', "'" + game['season'] + "'")} AS photo_url
        FROM players_box pb WHERE pb.gameid = %s AND pb.player <> 'School Totals'
        ORDER BY team, pts DESC NULLS LAST
    """, (gameid,))
    return jsonify({"game": game, "players": players})


@app.get("/api/games/<gameid>/prediction")
def game_prediction(gameid):
    """Return the pregame score distribution and the completed game's outcome."""
    import pandas as pd
    from modeling.form_projection import estimate_matchup
    from modeling.game_prediction import (
        get_or_create_metrics,
        get_or_create_prediction,
        matchup_distribution_metrics,
        store_metrics,
    )

    game = _query("""
        SELECT gameid, date, home_team, away_team, home_points, away_points,
               home_rank, away_rank
        FROM games WHERE gameid = %s ORDER BY date DESC LIMIT 1
    """, (gameid,), one=True)
    if game is None:
        return jsonify({"error": "Game not found"}), 404

    target = date.fromisoformat(str(game["date"])[:10])
    with closing(get_db_connection()) as connection:
        history = pd.read_sql_query("SELECT * FROM matchups WHERE date < %s", connection, params=(target,))
        net = pd.read_sql_query("SELECT team, net_rank, source_through_date FROM net_rankings", connection)
        try:
            prediction = get_or_create_prediction(
                game["away_team"], game["home_team"], target.isoformat(), "away",
                connection, history, net,
            )
        except (FileNotFoundError, ClientError, BotoCoreError, OSError):
            connection.rollback()
            try:
                prediction = estimate_matchup(game["away_team"], game["home_team"], "away", history)
            except ValueError as error:
                return jsonify({"error": f"Distribution unavailable: {error}"}), 503
        except (KeyError, IndexError, ValueError) as error:
            connection.rollback()
            return jsonify({"error": f"Distribution unavailable: {error}"}), 503

        metrics = get_or_create_metrics(
            game["away_team"], game["home_team"], target.isoformat(), connection,
        )
        if metrics is None:
            metrics = matchup_distribution_metrics(prediction)
            store_metrics(
                game["away_team"], game["home_team"], target.isoformat(), metrics, connection,
            )

    actual_winner = game["away_team"] if game["away_points"] > game["home_points"] else game["home_team"]
    margin = abs(game["away_points"] - game["home_points"])
    favorite = metrics["favorite"]
    underdog = metrics["underdog"]
    return jsonify(_normalize({
        "gameid": game["gameid"],
        "prediction": prediction,
        "metrics": metrics,
        "actual": {
            "away_points": game["away_points"],
            "home_points": game["home_points"],
            "winner": actual_winner,
            "margin": margin,
            "upset": actual_winner == underdog,
            "blowout": margin >= float(metrics["blowout_probability"]["margin"]),
            "favorite": favorite,
            "underdog": underdog,
        },
    }))


@app.get("/api/teams")
def teams_directory():
    query = request.args.get("q", "").strip()
    rows = _query(f"""
        SELECT DISTINCT c.team, c.conference,
               {_logo_sql('c.team')} AS logo_url
        FROM conferences c
        WHERE c.season = {_conference_season_sql()}
          AND c.conference <> 'Not D1' AND c.team ILIKE %s
        ORDER BY c.team LIMIT 400
    """, (f"%{query}%",))
    return jsonify(rows)


@app.get("/api/teams/<path:team>/transition")
def team_season_transition(team):
    as_of = _as_of_arg() or date.today()
    season = get_season(as_of)
    prior = previous_season(season)
    profile = _query(f"""
        SELECT c.team, c.conference, {_logo_sql('c.team')} AS logo_url
        FROM conferences c CROSS JOIN (SELECT %s::text AS team) requested
        WHERE c.season = %s AND {_conference_team_match_sql('c', 'requested.team')}
        ORDER BY c.team LIMIT 1
    """, (team, season), one=True)
    if profile is None:
        return jsonify({"error": "Team not found in the selected season"}), 404
    rosters = _query(f"""
        SELECT r.* FROM team_season_roster r
        CROSS JOIN (SELECT %s::text AS team) requested
        WHERE r.season = %s
           OR (r.season = %s AND {_conference_team_match_sql('r', 'requested.team')})
        ORDER BY r.team, r.player
    """, (profile["team"], prior, season))
    sums = ", ".join(f"SUM(pb.{stat}) AS {stat}" for stat in STAT_LABELS)
    prior_stats = _query(f"""
        SELECT pb.player, pb.team, COUNT(DISTINCT pb.gameid) AS gp,
               MAX(pb.date) AS last_game_date, {sums}
        FROM players_box pb JOIN games g ON g.gameid = pb.gameid
        WHERE g.season = %s AND pb.date <= %s AND pb.player <> 'School Totals'
        GROUP BY pb.player, pb.team
    """, (prior, as_of))
    aliases = _query("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type = 'team'")
    result = build_transition(profile["team"], season,
        [row for row in rosters if row["season"] == season],
        [row for row in rosters if row["season"] == prior], prior_stats,
        [(row["source_name"], row["canonical_name"]) for row in aliases])
    result.update(profile=profile, as_of=as_of.isoformat())
    return jsonify(result)


@app.get("/api/teams/<path:team>")
def team_detail(team):
    cutoff = _as_of_sql()
    season_at_cutoff = _season_at_cutoff_sql()
    team_row = _query(f"""
        SELECT c.team, c.conference,
               {_logo_sql('c.team')} AS logo_url,
               (SELECT n.net_rank FROM net_rankings n
                LEFT JOIN name_mappings nm ON nm.mapping_type = 'team' AND nm.source = 'net' AND nm.source_name = n.team
                WHERE (n.team = c.team OR nm.canonical_name = c.team
                   OR regexp_replace(n.team, ' St\\.$', ' State') = c.team)
                  AND n.season = {season_at_cutoff} AND n.ranking_date <= {cutoff}
                ORDER BY n.ranking_date DESC, n.source_through_date DESC LIMIT 1) AS net_rank,
               {_ap_rank_sql('c.team', cutoff)} AS ap_rank
        FROM conferences c
        WHERE c.season = {_conference_season_sql()} AND c.team = %s LIMIT 1
    """, (team,), one=True)
    if team_row is None:
        return jsonify({"error": "Team not found"}), 404
    stats = _query(f"""
        SELECT COUNT(*) AS games, COALESCE(SUM(team_win), 0) AS wins,
               COALESCE(SUM(team_loss), 0) AS losses,
               ROUND(AVG(team_pts)::numeric, 1) AS points,
               ROUND(AVG(opponent_pts)::numeric, 1) AS points_allowed,
               ROUND(AVG(team_trb)::numeric, 1) AS rebounds,
               ROUND(AVG(team_ast)::numeric, 1) AS assists,
               ROUND(AVG(team_ortg)::numeric, 1) AS offensive_rating,
               ROUND(AVG(team_drtg)::numeric, 1) AS defensive_rating,
               ROUND(AVG(team_netrtg)::numeric, 1) AS net_rating
        FROM matchups m CROSS JOIN (SELECT %s::text AS team) requested
        WHERE {_conference_team_match_sql('m', 'requested.team')}
          AND date <= {cutoff} AND season = {season_at_cutoff}
    """, (team,), one=True)
    rank_row = _query(f"""
        WITH averages AS (
            SELECT m.team, m.team_conference AS conference, COUNT(*) AS games,
                   AVG(m.team_pts) AS points, AVG(m.opponent_pts) AS points_allowed,
                   AVG(m.team_trb) AS rebounds, AVG(m.team_ast) AS assists,
                   AVG(m.team_ortg) AS offensive_rating,
                   AVG(m.team_drtg) AS defensive_rating,
                   AVG(m.team_netrtg) AS net_rating
            FROM matchups_w_conferences m
            WHERE m.team_conference <> 'Not D1'
              AND m.date <= {cutoff} AND m.season = {season_at_cutoff}
            GROUP BY m.team, m.team_conference HAVING COUNT(*) >= 3
        ), ranked AS (
            SELECT team,
                   RANK() OVER (ORDER BY points DESC NULLS LAST) AS points_national,
                   RANK() OVER (PARTITION BY conference ORDER BY points DESC NULLS LAST) AS points_conference,
                   RANK() OVER (ORDER BY points_allowed ASC NULLS LAST) AS points_allowed_national,
                   RANK() OVER (PARTITION BY conference ORDER BY points_allowed ASC NULLS LAST) AS points_allowed_conference,
                   RANK() OVER (ORDER BY rebounds DESC NULLS LAST) AS rebounds_national,
                   RANK() OVER (PARTITION BY conference ORDER BY rebounds DESC NULLS LAST) AS rebounds_conference,
                   RANK() OVER (ORDER BY assists DESC NULLS LAST) AS assists_national,
                   RANK() OVER (PARTITION BY conference ORDER BY assists DESC NULLS LAST) AS assists_conference,
                   RANK() OVER (ORDER BY offensive_rating DESC NULLS LAST) AS offensive_rating_national,
                   RANK() OVER (PARTITION BY conference ORDER BY offensive_rating DESC NULLS LAST) AS offensive_rating_conference,
                   RANK() OVER (ORDER BY defensive_rating ASC NULLS LAST) AS defensive_rating_national,
                   RANK() OVER (PARTITION BY conference ORDER BY defensive_rating ASC NULLS LAST) AS defensive_rating_conference,
                   RANK() OVER (ORDER BY net_rating DESC NULLS LAST) AS net_rating_national,
                   RANK() OVER (PARTITION BY conference ORDER BY net_rating DESC NULLS LAST) AS net_rating_conference
            FROM averages
        ) SELECT * FROM ranked WHERE team = %s
    """, (team,), one=True)
    stat_ranks = {}
    if rank_row:
        stat_ranks = {key: {"national": rank_row[f"{key}_national"], "conference": rank_row[f"{key}_conference"]}
                      for key in ("points", "points_allowed", "rebounds", "assists", "offensive_rating", "defensive_rating", "net_rating")}
    recent = _query(f"""
        SELECT g.gameid, g.date, g.home_team, g.away_team, g.home_points, g.away_points,
               {_ap_rank_sql('g.home_team', 'g.date')} AS home_rank,
               {_ap_rank_sql('g.away_team', 'g.date')} AS away_rank,
               {_ap_poll_date_sql('g.date')} AS ap_poll_date,
               {_logo_sql('g.home_team')} AS home_logo, {_logo_sql('g.away_team')} AS away_logo
        FROM games g CROSS JOIN (SELECT %s::text AS team) requested
        WHERE ({_conference_team_match_sql('requested', 'g.home_team')}
            OR {_conference_team_match_sql('requested', 'g.away_team')})
          AND g.date <= {cutoff} AND g.season = {season_at_cutoff}
        ORDER BY g.date DESC LIMIT 10
    """, (team,))
    upcoming = _query(f"""
        SELECT s.date, s.gameid, s.team, s.opponent, s.location, s.team_rank, s.opponent_rank,
               {_logo_sql('s.opponent')} AS opponent_logo
        FROM schedule s CROSS JOIN (SELECT %s::text AS team) requested
        WHERE {_conference_team_match_sql('s', 'requested.team')} AND s.date > {cutoff}
          AND s.season = {season_at_cutoff}
        ORDER BY s.date LIMIT 8
    """, (team,))
    roster = _query(f"""
        SELECT pb.player, COUNT(*) AS gp,
               ROUND(AVG(pb.pts)::numeric, 1) AS pts,
               ROUND(AVG(pb.trb)::numeric, 1) AS trb,
               ROUND(AVG(pb.ast)::numeric, 1) AS ast,
               {_player_photo_sql('pb.player', 'pb.team')} AS photo_url,
               RANK() OVER (ORDER BY AVG(pb.pts) DESC NULLS LAST) AS scoring_rank
        FROM players_box pb CROSS JOIN (SELECT %s::text AS team) requested
        WHERE {_conference_team_match_sql('pb', 'requested.team')} AND pb.player <> 'School Totals'
          AND pb.date <= {cutoff}
          AND pb.gameid IN (SELECT gameid FROM games WHERE season = {season_at_cutoff})
        GROUP BY pb.player, pb.team ORDER BY pts DESC NULLS LAST
    """, (team,))
    official_roster = _query(f"""
        SELECT r.player, r.player_id, r.jersey_number, r.class_year, r.height, r.weight,
               {_player_photo_sql('r.player', 'r.team')} AS photo_url
        FROM team_season_roster r CROSS JOIN (SELECT %s::text AS team) requested
        WHERE r.season = {season_at_cutoff}
          AND {_conference_team_match_sql('r', 'requested.team')}
        ORDER BY r.player
    """, (team,))
    if official_roster:
        production = {row["player"]: row for row in roster}
        roster = [{"gp": 0, "pts": None, "trb": None, "ast": None, "scoring_rank": None,
                   **production.get(row["player"], {}), **row} for row in official_roster]
        roster.sort(key=lambda row: (row["pts"] is None, -(row["pts"] or 0), row["player"]))
    return jsonify({"team": team_row, "stats": stats, "stat_ranks": stat_ranks, "recent_games": recent, "upcoming_games": upcoming, "roster": roster})


@app.get("/api/players")
def players_directory():
    query = request.args.get("q", "").strip()
    cutoff = _as_of_sql()
    season_at_cutoff = _season_at_cutoff_sql()
    rows = _query(f"""
        SELECT pb.player, pb.team, c.conference, COUNT(*) AS gp,
               ROUND(AVG(pb.pts)::numeric, 1) AS pts,
               ROUND(AVG(pb.trb)::numeric, 1) AS trb,
               ROUND(AVG(pb.ast)::numeric, 1) AS ast,
               {_player_photo_sql('pb.player', 'pb.team')} AS photo_url
        FROM players_box pb
        JOIN games g ON g.gameid = pb.gameid
        LEFT JOIN conferences c
          ON c.season = g.season AND {_conference_team_match_sql('c', 'pb.team')}
        WHERE pb.player <> 'School Totals' AND (pb.player ILIKE %s OR pb.team ILIKE %s)
          AND c.conference IS NOT NULL AND c.conference <> 'Not D1'
          AND pb.gameid IN (SELECT gameid FROM games WHERE season = {season_at_cutoff} AND date <= {cutoff})
        GROUP BY pb.player, pb.team, c.conference
        ORDER BY gp DESC, pb.player LIMIT 80
    """, (f"%{query}%", f"%{query}%"))
    return jsonify(rows)


@app.get("/api/players/<path:player>")
def player_detail(player):
    team = request.args.get("team", "")
    cutoff = _as_of_sql()
    season_at_cutoff = _season_at_cutoff_sql()
    summary = _query(f"""
        SELECT pb.player, pb.team, c.conference, COUNT(*) AS gp,
               COUNT(*) FILTER (WHERE pb.role = 'Starter') AS gs,
               ROUND(AVG(pb.mp)::numeric, 1) AS minutes,
               ROUND(AVG(pb.pts)::numeric, 1) AS pts,
               ROUND(AVG(pb.trb)::numeric, 1) AS trb,
               ROUND(AVG(pb.ast)::numeric, 1) AS ast,
               ROUND(AVG(pb.stl)::numeric, 1) AS stl,
               ROUND(AVG(pb.blk)::numeric, 1) AS blk,
               ROUND(SUM(pb.fgm)::numeric / NULLIF(SUM(pb.fga), 0), 3) AS fg_pct,
               ROUND(SUM(pb.fg3m)::numeric / NULLIF(SUM(pb.fg3a), 0), 3) AS fg3_pct,
               {_player_photo_sql('pb.player', 'pb.team')} AS photo_url
        FROM players_box pb
        JOIN games g ON g.gameid = pb.gameid
        LEFT JOIN conferences c
          ON c.season = g.season AND {_conference_team_match_sql('c', 'pb.team')}
        WHERE pb.player = %s AND (%s = '' OR pb.team = %s)
          AND pb.gameid IN (SELECT gameid FROM games WHERE season = {season_at_cutoff} AND date <= {cutoff})
        GROUP BY pb.player, pb.team, c.conference ORDER BY gp DESC LIMIT 1
    """, (player, team, team), one=True)
    if summary is None:
        return jsonify({"error": "Player not found"}), 404
    rank_stats = ("pts", "trb", "ast", "stl", "blk", "mp", "fg_pct", "fg3_pct")
    rank_columns = ", ".join(
        f"RANK() OVER ({'PARTITION BY ' + partition + ' ' if partition else ''}ORDER BY {stat} DESC NULLS LAST) AS {stat}_{scope}"
        for stat in rank_stats
        for partition, scope in (("team", "team"), ("conference", "conference"), ("", "national"))
    )
    averages = ", ".join(
        "CASE WHEN SUM(pb.fga) >= 15 THEN SUM(pb.fgm)::float / NULLIF(SUM(pb.fga), 0) END AS fg_pct" if stat == "fg_pct"
        else "CASE WHEN SUM(pb.fg3a) >= 6 THEN SUM(pb.fg3m)::float / NULLIF(SUM(pb.fg3a), 0) END AS fg3_pct" if stat == "fg3_pct"
        else f"AVG(pb.{stat}) AS {stat}" for stat in rank_stats
    )
    rank_row = _query(f"""
        WITH averages AS (
            SELECT pb.player, pb.team, c.conference, {averages}
            FROM players_box pb
            JOIN games g ON g.gameid = pb.gameid
            JOIN conferences c
              ON c.season = g.season AND {_conference_team_match_sql('c', 'pb.team')}
            WHERE c.conference <> 'Not D1' AND pb.player <> 'School Totals'
              AND pb.gameid IN (SELECT gameid FROM games WHERE season = {season_at_cutoff} AND date <= {cutoff})
            GROUP BY pb.player, pb.team, c.conference HAVING COUNT(*) >= 3
        ), ranked AS (SELECT player, team, fg_pct, fg3_pct, {rank_columns} FROM averages)
        SELECT * FROM ranked WHERE player = %s AND team = %s
    """, (summary["player"], summary["team"]), one=True)
    ranks = {stat: {scope: rank_row[f"{stat}_{scope}"] for scope in ("team", "conference", "national")}
             for stat in rank_stats if stat not in ("fg_pct", "fg3_pct") or rank_row[stat] is not None} if rank_row else {}
    games = _query(f"""
        SELECT gameid, date, team, opponent, result, role, mp, pts, trb, ast, stl, blk, fgm, fga, fg3m, fg3a, ftm, fta
        FROM players_box WHERE player = %s AND team = %s
          AND gameid IN (SELECT gameid FROM games WHERE season = {season_at_cutoff} AND date <= {cutoff})
        ORDER BY date DESC LIMIT 20
    """, (summary["player"], summary["team"]))
    return jsonify({"player": summary, "ranks": ranks, "games": games})


@app.get("/api/rankings")
def rankings():
    source = request.args.get("source", "net")
    as_of = _as_of_arg()
    if source == "ap":
        requested_poll = request.args.get("poll_date", "").strip()
        if requested_poll:
            try:
                date.fromisoformat(requested_poll)
            except ValueError:
                return jsonify({"error": "poll_date must use YYYY-MM-DD format"}), 400
            selected_poll = _query("""
                SELECT poll_id, poll_date, season
                FROM ap_polls WHERE poll_date = %s
                GROUP BY poll_id, poll_date, season ORDER BY poll_id DESC LIMIT 1
            """, (requested_poll,), one=True)
        else:
            selected_poll = _query("""
                SELECT poll_id, poll_date, season
                FROM ap_polls
                WHERE poll_date::date <= COALESCE(%s::date, (SELECT MAX(date) FROM games))
                GROUP BY poll_id, poll_date, season ORDER BY poll_date::date DESC, poll_id DESC LIMIT 1
            """, (as_of,), one=True)
        if selected_poll is None:
            return jsonify({"source": source, "through_date": None, "selected_poll": None, "polls": [], "rows": []})
        rows = _query(f"""
            SELECT a.rank, a.team, c.conference, a.wins, a.losses, a.points,
                   a.poll_date AS through_date,
                   {_logo_sql('a.team')} AS logo_url
            FROM ap_polls a
            LEFT JOIN conferences c
              ON c.season = a.season AND {_conference_team_match_sql('c', 'a.team')}
            WHERE a.poll_id = %s ORDER BY a.rank
        """, (selected_poll["poll_id"],))
        polls = _query("""
            SELECT poll_id, poll_date, season
            FROM ap_polls
            GROUP BY poll_id, poll_date, season
            ORDER BY poll_date::date DESC, poll_id DESC
        """)
        return jsonify({"source": source, "through_date": selected_poll["poll_date"],
                        "selected_poll": selected_poll, "polls": polls, "rows": rows})
    elif source == "kenpom":
        rows = _query(f"""
            SELECT kenpom_rank AS rank, team, conference, record, net_rating, off_rating, def_rating, tempo,
                   ranking_date AS through_date,
                   {_logo_sql('k.team')} AS logo_url
            FROM kenpom_rankings k
            WHERE ranking_date = (SELECT MAX(ranking_date) FROM kenpom_rankings
                                  WHERE ranking_date <= COALESCE(%s::date, (SELECT MAX(date) FROM games)))
            ORDER BY kenpom_rank
        """, (as_of,))
    elif source == "net":
        rows = _query(f"""
            SELECT net_rank AS rank, team, conference, wins, losses,
                   quad1_wins, quad1_losses, quad2_wins, quad2_losses,
                   source_through_date AS through_date,
                   {_logo_sql('n.team')} AS logo_url
            FROM net_rankings n
            WHERE ranking_date = (SELECT MAX(ranking_date) FROM net_rankings
                                  WHERE ranking_date <= COALESCE(%s::date, (SELECT MAX(date) FROM games)))
            ORDER BY net_rank
        """, (as_of,))
        rows = _canonicalize_rankings(rows)
    else:
        return jsonify({"error": "source must be net, kenpom, or ap"}), 400
    return jsonify({"source": source, "through_date": rows[0]["through_date"] if rows else None, "rows": rows})


LEADER_STATS = {
    "pts": "points", "trb": "rebounds", "ast": "assists", "stl": "steals",
    "blk": "blocks", "fg3m": "three_pointers", "team_pts": "points",
    "team_trb": "rebounds", "team_ast": "assists", "team_netrtg": "net_rating",
}


@app.get("/api/leaders")
def leaders():
    scope = request.args.get("scope", "players")
    stat = request.args.get("stat", "pts")
    conference = request.args.get("conference", "")
    cutoff = _as_of_sql()
    if stat not in LEADER_STATS or (scope == "players" and stat.startswith("team_")) or (scope == "teams" and not stat.startswith("team_")):
        return jsonify({"error": "Invalid scope or stat"}), 400
    if scope == "players":
        rows = _query(f"""
            SELECT pb.player AS name, pb.team, c.conference, COUNT(*) AS games,
                   ROUND(AVG(pb.{stat})::numeric, 1) AS value,
                   {_player_photo_sql('pb.player', 'pb.team')} AS image_url
            FROM players_box pb
            JOIN games g ON g.gameid = pb.gameid
            LEFT JOIN conferences c
              ON c.season = g.season AND {_conference_team_match_sql('c', 'pb.team')}
            WHERE pb.player <> 'School Totals' AND (%s = '' OR c.conference = %s)
              AND c.conference IS NOT NULL AND c.conference <> 'Not D1'
              AND pb.date <= {cutoff}
            GROUP BY pb.player, pb.team, c.conference HAVING COUNT(*) >= 3
            ORDER BY value DESC NULLS LAST, games DESC LIMIT 25
        """, (conference, conference))
    else:
        rows = _query(f"""
            SELECT m.team AS name, c.conference, COUNT(*) AS games,
                   ROUND(AVG(m.{stat})::numeric, 1) AS value,
                   {_logo_sql('m.team')} AS image_url
            FROM matchups m LEFT JOIN conferences c
              ON c.season = m.season AND {_conference_team_match_sql('c', 'm.team')}
            WHERE (%s = '' OR c.conference = %s)
              AND c.conference IS NOT NULL AND c.conference <> 'Not D1'
              AND m.date <= {cutoff}
            GROUP BY m.team, c.conference HAVING COUNT(*) >= 3
            ORDER BY value DESC NULLS LAST, games DESC LIMIT 25
        """, (conference, conference))
    return jsonify({"scope": scope, "stat": stat, "label": LEADER_STATS[stat], "rows": rows})


@app.get("/api/conferences")
def platform_conferences():
    return jsonify(_query(f"SELECT DISTINCT conference FROM conferences WHERE season = {_conference_season_sql()} AND conference IS NOT NULL AND conference <> 'Not D1' ORDER BY conference"))


@app.get("/api/conferences/<path:name>/standings")
def platform_conference_standings(name):
    cutoff = _as_of_sql()
    rows = _query(f"""
        SELECT m.team,
               SUM(m.team_win) AS wins, SUM(m.team_loss) AS losses,
               SUM(m.team_win) FILTER (WHERE oc.conference = %s) AS conference_wins,
               SUM(m.team_loss) FILTER (WHERE oc.conference = %s) AS conference_losses,
               {_ap_rank_sql('m.team', cutoff)} AS ap_rank,
               {_logo_sql('m.team')} AS logo_url
        FROM matchups m
        JOIN conferences c
          ON c.season = m.season AND {_conference_team_match_sql('c', 'm.team')}
        LEFT JOIN conferences oc
          ON oc.season = m.season AND {_conference_team_match_sql('oc', 'm.opponent')}
        WHERE c.conference = %s AND m.date <= {cutoff}
        GROUP BY m.team ORDER BY conference_wins DESC NULLS LAST, conference_losses, wins DESC
    """, (name, name, name))
    return jsonify({"conference": name, "rows": rows})


@app.get("/api/bracket/watchlist")
def bracket_watchlist():
    cutoff = _as_of_sql()
    rows = _query(f"""
        SELECT net_rank AS rank, team, conference, wins, losses, source_through_date AS through_date,
               {_logo_sql('n.team')} AS logo_url
        FROM net_rankings n
        WHERE ranking_date = (SELECT MAX(ranking_date) FROM net_rankings WHERE ranking_date <= {cutoff})
        ORDER BY net_rank LIMIT 68
    """)
    rows = _canonicalize_rankings(rows)
    return jsonify({"through_date": rows[0]["through_date"] if rows else None, "rows": rows})


@app.get("/api/bracket/projection")
def bracket_projection():
    from utility.bracket_projection import build_projection
    cutoff = _as_of_sql()

    rows = _query(f"""
        SELECT n.net_rank, n.team, n.conference, n.wins, n.losses,
               n.source_through_date AS through_date, {_logo_sql('n.team')} AS logo_url
        FROM net_rankings n
        WHERE n.ranking_date = (SELECT MAX(ranking_date) FROM net_rankings WHERE ranking_date <= {cutoff})
        ORDER BY n.net_rank
    """)
    if not rows:
        return jsonify({"error": "NET rankings are not available for a projection"}), 503
    rows = _canonicalize_rankings(rows)
    winners = _query("""
        SELECT conference, team FROM conference_tournament_winners
        WHERE season = %s
    """, (int(rows[0]["through_date"][:4]),))
    try:
        result = build_projection(rows, {row["conference"]: row["team"] for row in winners})
    except ValueError as error:
        return jsonify({"error": str(error)}), 503
    return jsonify(result)


@app.get("/api/matchup/predict")
def matchup_predict():
    team = request.args.get("team", "").strip()
    opponent = request.args.get("opponent", "").strip()
    target = _date_arg()
    location = request.args.get("location", "neutral")
    if not team or not opponent or team == opponent or target is None or location not in {"home", "away", "neutral"}:
        return jsonify({"error": "Choose two different teams, a date, and a location"}), 400

    import pandas as pd
    from modeling.form_projection import estimate_matchup
    from modeling.game_prediction import get_or_create_prediction

    with closing(get_db_connection()) as connection:
        history = pd.read_sql_query("SELECT * FROM matchups WHERE date < %s", connection, params=(target,))
        net = pd.read_sql_query("SELECT team, net_rank, source_through_date FROM net_rankings", connection)
        if history.empty or net.empty:
            return jsonify({"error": "Prediction data is not available yet"}), 503
        try:
            result = get_or_create_prediction(team, opponent, target.isoformat(), location, connection, history, net)
        except (FileNotFoundError, ClientError, BotoCoreError, OSError) as error:
            connection.rollback()
            try:
                result = estimate_matchup(team, opponent, location, history)
            except ValueError as estimate_error:
                return jsonify({"error": f"Projection unavailable: {estimate_error}"}), 503
        except (KeyError, IndexError, ValueError) as error:
            connection.rollback()
            return jsonify({"error": f"Projection unavailable: {error}"}), 503
    return jsonify(_normalize(result))



if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", 4000)),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
    )



