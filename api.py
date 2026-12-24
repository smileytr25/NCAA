from enum import CONFORM
from operator import is_
import psycopg2
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from decimal import Decimal
import math
import gzip
import re
from functools import lru_cache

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
import threading
from pathlib import Path 
import joblib 
from scipy.interpolate import interp1d 
from selenium import webdriver 
from selenium.webdriver.chrome.options import Options 
from selenium.webdriver.chrome.service import Service 
from selenium.webdriver.common.by import By 
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from dotenv import load_dotenv
load_dotenv()  # ANTHROPIC_API_KEY and other private settings live in the ignored .env.
from utility.db import get_db_connection
from utility.march_lab_cache import SnapshotCache
from utility.api_db import query_connection, close_query_connection, commit_query_connection
from utility.util import get_season, arizona_today
from utility.rosters import PHOTO_BASE_URL, photo_url
from utility.season_transition import STAT_LABELS, build_transition, previous_season
from utility.recruiting import attach_roster_photos, freshman_class_year, match_recruits, rank_classes
from utility.team_analytics import FACTOR_STATS, concentration, factor_profile, resilience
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
    default_prediction,
    apply_ranking_perspective,
)
from modeling.adjusted_efficiency import AdjustedEfficiencyModel
from modeling.data import load_history, load_net_rankings

def _load_local_frames():
    global players_box_df, matchups_df, conferences_df, ap_poll, logo_images_df, schedule_df, games_df, net_rankings_df, kenpom_rankings_df, team_ratings_df, conference_tournament_winners, conferences, team_ratings
    conn = get_db_connection()
    from utility.schedule_guards import apply_schedule_corrections
    apply_schedule_corrections(conn)
    conn.commit()


    players_box_df = pd.read_sql("SELECT * FROM players_box_w_conferences", conn)
    matchups_df = pd.read_sql("SELECT * FROM matchups_w_conferences", conn)
    conferences_df = pd.read_sql("""
        SELECT * FROM conferences
        WHERE season = COALESCE(
            (SELECT season FROM display_games ORDER BY date DESC LIMIT 1),
            (SELECT MAX(season) FROM conferences)
        )
    """, conn)
    ap_poll = pd.read_sql("SELECT * FROM current_ap", conn)
    logo_images_df = pd.read_sql("SELECT * FROM logo_images", conn)
    schedule_df = pd.read_sql("SELECT * FROM display_schedule", conn)
    games_df = pd.read_sql("SELECT * FROM display_games", conn)
    net_rankings_df = pd.read_sql("SELECT * FROM net_rankings", conn)
    kenpom_rankings_df = pd.read_sql("SELECT * FROM kenpom_rankings", conn)
    team_ratings_df = pd.read_sql("SELECT * FROM team_ratings", conn)
    conference_tournament_winners = pd.read_sql("SELECT * FROM conference_tournament_winners", conn)
    conn.commit()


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
    conn.close()


_load_local_frames()

app = Flask(__name__)
CORS(app)
app.teardown_appcontext(close_query_connection)

# Version and update controls; also serves frontend/dist when NCAA_SERVE_FRONTEND=1 (the desktop app).
from utility.desktop_api import register as register_desktop_routes
# On a cloud server (NCAA_CLOUD=1): every request needs the access key, and the Mac-only routes are off.
from utility.cloud import install as install_cloud_gate
install_cloud_gate(app)
register_desktop_routes(app)
# Phone -> TV: the phone opens games on the TV app through whichever server they share.
from utility.remote import blueprint as remote_blueprint
app.register_blueprint(remote_blueprint)

from utility.sqlite_sync import SNAPSHOTS
from modeling.model_prediction import MODEL_DIR, load_models
_snapshot_refresh_lock = threading.Lock()

def _local_file_stamp():
    files = [SNAPSHOTS / 'manifest.json', MODEL_DIR / 'model_manifest.json']
    return tuple(path.stat().st_mtime_ns if path.exists() else None for path in files)

_local_file_revision = _local_file_stamp()

@app.before_request
def _refresh_pulled_sqlite_data():
    global _local_file_revision, _march_lab_snapshots
    revision = _local_file_stamp()
    if revision == _local_file_revision:
        return
    with _snapshot_refresh_lock:
        if revision == _local_file_revision:
            return
        if revision[0] != _local_file_revision[0]:
            _load_local_frames()
            _prediction_inputs.cache_clear()
            if '_march_lab_snapshots' in globals():
                from utility.march_lab_cache import SnapshotCache
                _march_lab_snapshots = SnapshotCache()
        if revision[1] != _local_file_revision[1]:
            load_models.cache_clear()
        _local_file_revision = revision


PREDICTION_SAMPLES = 6000
PREDICTION_SIMS = 60


@lru_cache(maxsize=8)
def _prediction_inputs(cutoff_text):
    cutoff = date.fromisoformat(cutoff_text)
    with closing(get_db_connection()) as connection:
        history = load_history(connection, cutoff)
        net = load_net_rankings(connection, cutoff)
        from modeling.data import load_pregame_kenpom
        kenpom = load_pregame_kenpom(connection, cutoff)
    if history.empty:
        return history, net, None, kenpom
    try:
        model = AdjustedEfficiencyModel(history)
    except ValueError:
        model = None
    return history, net, model, kenpom


def _default_game_prediction(game, location, target):
    rows = _query("SELECT team FROM conferences WHERE season=%s AND conference <> 'Not D1'",
                  (game.get("season") or get_season(target),))
    d1_teams = {row["team"] for row in rows}
    return default_prediction(game["away_team"], game["home_team"], location,
                              game["away_team"] in d1_teams, game["home_team"] in d1_teams)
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
    """Look up a team logo through the local canonical aliases."""
    return f"""(
        SELECT logo_url FROM (
        SELECT li.logo_url, (li.name = {team_column}) AS exact_match,
               (REPLACE(li.name, '–', '-') = REPLACE({team_column}, '–', '-')) AS punctuation_match,
               li.season AS logo_season FROM logo_images li
        LEFT JOIN name_mappings nm ON nm.mapping_type = 'team' AND nm.source = 'logo'
          AND ((nm.source_name = li.name AND nm.canonical_name = REPLACE({team_column}, '–', '-'))
            OR (nm.canonical_name = li.name AND nm.source_name = REPLACE({team_column}, '–', '-')))
        WHERE li.name = {team_column}
           OR REPLACE(li.name, '–', '-') = REPLACE({team_column}, '–', '-')
           OR LOWER(REGEXP_REPLACE(li.name, '[^[:alnum:]]', '', 'g')) =
              LOWER(REGEXP_REPLACE({team_column}, '[^[:alnum:]]', '', 'g'))
           OR nm.source_name IS NOT NULL
        ) logo_choices
        ORDER BY exact_match DESC, punctuation_match DESC, logo_season DESC LIMIT 1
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
    """Match punctuation and aliases using a hashable, uncorrelated alias set.

    A correlated EXISTS here scans mappings for every box-score/conference pair.
    Keep the mapping relation independent of the outer rows so Postgres builds
    it once, including both alias directions.
    """
    conference_team = f"{conference_alias}.team"
    return f"""(
        REPLACE({conference_team}, '–', '-') = REPLACE({team_column}, '–', '-')
        OR (REPLACE({conference_team}, '–', '-'), REPLACE({team_column}, '–', '-')) IN (
            SELECT REPLACE(nm.canonical_name, '–', '-'), REPLACE(nm.source_name, '–', '-')
            FROM name_mappings nm WHERE nm.mapping_type = 'team'
            UNION ALL
            SELECT REPLACE(nm.source_name, '–', '-'), REPLACE(nm.canonical_name, '–', '-')
            FROM name_mappings nm WHERE nm.mapping_type = 'team'
        )
    )"""


def _conference_source_sql(alias="c"):
    """Expand the small membership table once, then equality-join source names.

    UNION deduplicates aliases so multiple mapping sources cannot multiply stats.
    Both directions preserve the existing one-hop team matching behavior.
    """
    return f"""(
        SELECT membership.*, REPLACE(membership.team, '–', '-') AS source_team
        FROM conferences membership
        UNION
        SELECT membership.*, aliases.source_team
        FROM conferences membership
        JOIN (
            SELECT REPLACE(canonical_name, '–', '-') AS team,
                   REPLACE(source_name, '–', '-') AS source_team
            FROM name_mappings WHERE mapping_type = 'team'
            UNION
            SELECT REPLACE(source_name, '–', '-'), REPLACE(canonical_name, '–', '-')
            FROM name_mappings WHERE mapping_type = 'team'
        ) aliases ON aliases.team = REPLACE(membership.team, '–', '-')
    ) {alias}"""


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


def _schedule_ap_rank_sql(team_column):
    cutoff = min(_as_of_arg() or arizona_today(), arizona_today()).isoformat()
    return _ap_rank_sql(team_column, f"LEAST(s.date, '{cutoff}'::date)")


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
    with query_connection() as connection:
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(sql, params)
            result = cursor.fetchone() if one else cursor.fetchall()
    return _normalize(dict(result) if one and result else None if one else [dict(row) for row in result])


def _canonicalize_rankings(rows, source="net", site_conferences=False):
    if not rows:
        return rows
    directory = _query(f"""
        SELECT c.team, c.conference, {_logo_sql('c.team')} AS logo_url
        FROM conferences c
        WHERE c.season = { _conference_season_sql() }
          AND c.conference <> 'Not D1'
    """)
    canonical = {row["team"]: row["logo_url"] for row in directory}
    # The site's conference names, not each source's own ("B12" from KenPom), so filters and labels agree.
    conference_of = {row["team"]: row["conference"] for row in directory}
    from utility.standings import team_resolver
    aliases = _query("""
        SELECT source_name, canonical_name FROM name_mappings
        WHERE mapping_type = 'team'
    """)
    resolve = team_resolver(directory, aliases)
    for row in rows:
        team = resolve(row["team"])
        row["team"] = team
        if site_conferences:
            row["conference"] = conference_of.get(team) or row.get("conference")
        if not row.get("logo_url"):
            row["logo_url"] = canonical.get(team)
    missing = [row for row in rows if not row.get('logo_url')]
    if missing:
        logos = _query("""SELECT DISTINCT ON (name) name AS team, logo_url
            FROM logo_images WHERE logo_url IS NOT NULL ORDER BY name, season DESC""")
        resolve_logo = team_resolver(logos, aliases)
        logo_by_team = {row['team']: row['logo_url'] for row in logos}
        for row in missing:
            row['logo_url'] = logo_by_team.get(resolve_logo(row['team']))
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
    return f"DATE '{value.isoformat()}'" if value else "(SELECT MAX(date) FROM display_games)"


@app.get("/api/timepoints")
def timepoints():
    rows = _query("""
        WITH points AS (
            SELECT date FROM display_games WHERE date IS NOT NULL
            UNION
            SELECT date FROM display_schedule WHERE date IS NOT NULL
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
    latest_result = _query("SELECT MAX(date) AS latest_result_date FROM display_games", one=True)
    latest_result_date = latest_result["latest_result_date"] if latest_result else None
    seasons = _query("""
        WITH scheduled AS (
            SELECT season FROM display_schedule WHERE season IS NOT NULL GROUP BY season
        ), results AS (
            SELECT season, MAX(date) AS latest_result_date
            FROM display_games GROUP BY season
        ), observations AS (
            SELECT season, poll_date::date AS observed_date FROM ap_polls
            UNION ALL
            SELECT season, ranking_date FROM kenpom_rankings
            UNION ALL
            SELECT season, source_through_date FROM net_rankings
        ), latest AS (
            SELECT season, MAX(observed_date) AS observed_date
            FROM observations WHERE observed_date <= %s GROUP BY season
        )
        SELECT s.season,
               COALESCE(r.latest_result_date, l.observed_date) AS default_date
        FROM scheduled s
        LEFT JOIN results r ON r.season = s.season
        LEFT JOIN latest l ON l.season = s.season
        WHERE r.season IS NOT NULL OR l.season IS NOT NULL
        ORDER BY s.season DESC
    """, (arizona_today(),))
    season_defaults = {
        row["season"]: row["default_date"]
        for row in seasons
        if row["default_date"] is not None
    }
    for result in _espn_latest_results():
        observed = result["latest_result_date"]
        season_defaults[result["season"]] = max(season_defaults.get(result["season"], observed), observed)
        latest_result_date = max(latest_result_date or observed, observed)
    season_defaults = dict(sorted(season_defaults.items(), reverse=True))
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
            FROM display_games
            WHERE season = {_conference_season_sql()}
              AND (%s::date IS NULL OR date <= %s::date)
        )
        SELECT cutoff.date AS latest_game_date,
               (SELECT COUNT(*) FROM display_games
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
            WHERE season = {_conference_season_sql()} AND poll_date::date <= COALESCE(%s::date, CURRENT_DATE)
            GROUP BY poll_id, poll_date
            ORDER BY poll_date::date DESC, poll_id DESC LIMIT 1
        )
        ORDER BY a.rank LIMIT 8
    """, (as_of,))
    if top_25:
        top_25 = _attach_standings_records(top_25)
    ranking_label = "AP Top 25"
    if not top_25:
        top_25 = _query(f"""
            SELECT net_rank AS rank, team, wins, losses,
                   {_logo_sql('n.team')} AS logo_url
            FROM net_rankings n
            WHERE ranking_date = (SELECT MAX(ranking_date) FROM net_rankings
                                  WHERE ranking_date <= COALESCE(%s::date, (SELECT MAX(date) FROM display_games)))
            ORDER BY net_rank LIMIT 8
        """, (as_of,))
        top_25 = _canonicalize_rankings(top_25)
        ranking_label = "NET leaders"
    recent = _query(f"""
        SELECT gameid, date, season, home_team, away_team, home_points, away_points,
               {_ap_rank_sql('g.home_team', 'g.date')} AS home_rank,
               {_ap_rank_sql('g.away_team', 'g.date')} AS away_rank,
               {_ap_poll_date_sql('g.date')} AS ap_poll_date,
               {_logo_sql('g.home_team')} AS home_logo,
               {_logo_sql('g.away_team')} AS away_logo
        FROM (
            -- Pick the seven games first (Home's lead card plus a full grid of six): the rank and logo
            -- lookups above cost a subquery per row.
            SELECT * FROM display_games
            WHERE season = {_conference_season_sql()}
              AND date <= COALESCE(%s::date, (SELECT MAX(date) FROM display_games WHERE season = {_conference_season_sql()}))
            ORDER BY date DESC, gameid DESC LIMIT 7
        ) g
        ORDER BY g.date DESC, g.gameid DESC
    """, (as_of,))
    upcoming = _query(f"""
        SELECT s.gameid, s.date, s.season,
               s.team AS away_team, s.opponent AS home_team,
               {_schedule_ap_rank_sql('s.team')} AS away_rank, {_schedule_ap_rank_sql('s.opponent')} AS home_rank,
               {_logo_sql('s.team')} AS away_logo,
               {_logo_sql('s.opponent')} AS home_logo
        FROM display_schedule s
        WHERE s.season = {_conference_season_sql()}
          AND s.location = 'away'
          AND s.date > COALESCE(%s::date, CURRENT_DATE)
        ORDER BY s.date, s.gameid
        LIMIT 14
    """, (as_of,))
    upcoming = _dedupe_schedule(upcoming)[:7]
    score_cutoff = min(as_of or arizona_today(), arizona_today())
    # Scheduled games from the last two days that ESPN already has as final can join the
    # recent results. Merge on teams and dates first, then look up ranks and logos for
    # only the cards shown: those lookups cost a subquery per row.
    pending = _query("""SELECT s.gameid,s.date,s.season,s.team AS away_team,s.opponent AS home_team
        FROM display_schedule s WHERE s.season=%s AND s.location='away' AND s.date BETWEEN %s AND %s
        ORDER BY s.date DESC,s.gameid""", (get_season(score_cutoff), score_cutoff-timedelta(days=1), score_cutoff))
    pending = [game for game in _attach_watch_options(_dedupe_schedule(pending))
               if game.get("score_status") == "final" and game.get("away_points") is not None]
    _attach_watch_options(recent + upcoming)
    from utility.game_broadcasts import merge_final_cards
    aliases = _query("SELECT source_name,canonical_name FROM name_mappings WHERE mapping_type='team'")
    recent = merge_final_cards(recent, pending, aliases)[:7]
    shown = [game for game in recent if "away_logo" not in game]
    if shown:
        details = {row["gameid"]: row for row in _query(f"""SELECT s.gameid,
                {_schedule_ap_rank_sql('s.team')} AS away_rank,{_schedule_ap_rank_sql('s.opponent')} AS home_rank,
                {_logo_sql('s.team')} AS away_logo,{_logo_sql('s.opponent')} AS home_logo
            FROM display_schedule s WHERE s.location='away' AND s.gameid=ANY(%s::text[])""",
            ([game["gameid"] for game in shown],))}
        for game in shown:
            game.update({key: value for key, value in details.get(game["gameid"], {}).items() if key != "gameid"})
    kp = _watch_kenpom(score_cutoff)
    kenpom_ranks = {row["team"]: row["kenpom_rank"] for row in kp}
    kenpom_names = {row["source_name"]: row["canonical_name"] for row in aliases}
    for game in recent + upcoming:
        for side in ("away", "home"):
            team = game[f"{side}_team"]
            game[f"{side}_kenpom_rank"] = kenpom_ranks.get(team, kenpom_ranks.get(kenpom_names.get(team)))
    return jsonify({"summary": summary, "top_25": top_25, "ranking_label": ranking_label,
                    "ranking_through_date": top_25[0]["through_date"] if top_25 else None,
                    "recent_games": recent, "upcoming_games": upcoming,
                    "season": get_season(as_of or date.today()),
                    "preseason": not bool(summary and summary.get("latest_game_date"))})


@app.get("/api/timeline")
def season_timeline():
    from utility.timeline import timeline
    today = arizona_today()
    cutoff = _as_of_arg() if "as_of" in request.args else today
    if not cutoff or cutoff > today:
        return jsonify(error="Choose a valid date through today."), 400
    return jsonify(_normalize(timeline(_query, _dedupe_schedule, cutoff, today, _watch_kenpom)))


@app.get("/api/games/calendar")
def games_calendar():
    calendar = _query("""
        SELECT (SELECT MIN(date) FROM display_games) AS min_date,
               GREATEST((SELECT MAX(date) FROM display_games), (SELECT MAX(date) FROM display_schedule)) AS max_date,
               (SELECT MAX(date) FROM display_games) AS latest_result_date
    """, one=True)
    for result in _espn_latest_results():
        observed = result["latest_result_date"]
        calendar["latest_result_date"] = max(calendar.get("latest_result_date") or observed, observed)
    return jsonify(calendar)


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
        FROM display_games g WHERE g.date = %s ORDER BY gameid
    """, (target,))
    players = _query(f"""
        SELECT pb.*,
               {_player_photo_sql('pb.player', 'pb.team', "'" + get_season(target) + "'")} AS photo_url
        FROM players_box pb WHERE pb.date = %s AND pb.player <> 'School Totals'
        ORDER BY pts DESC NULLS LAST, player
    """, (target,))
    scheduled = _query(f"""
        SELECT s.gameid, s.date, s.season, s.team AS away_team, s.opponent AS home_team,
               {_schedule_ap_rank_sql('s.team')} AS away_rank, {_schedule_ap_rank_sql('s.opponent')} AS home_rank,
               {_logo_sql('s.team')} AS away_logo,
               {_logo_sql('s.opponent')} AS home_logo
        FROM display_schedule s WHERE s.date = %s AND s.location = 'away'
          AND NOT EXISTS (
              SELECT 1 FROM display_games g
              WHERE g.gameid = s.gameid
                 OR (g.date = s.date
                     AND ((
                         {_canonical_team_sql('g.away_team')} = {_canonical_team_sql('s.team')}
                         AND {_canonical_team_sql('g.home_team')} = {_canonical_team_sql('s.opponent')}
                     ) OR (
                         {_canonical_team_sql('g.away_team')} = {_canonical_team_sql('s.opponent')}
                         AND {_canonical_team_sql('g.home_team')} = {_canonical_team_sql('s.team')}
                     )))
          )
        ORDER BY s.gameid
    """, (target,))
    scheduled = _dedupe_schedule(scheduled)
    cutoff = min(target, _as_of_arg() or target)
    kp = _watch_kenpom(cutoff)
    ranks = {row["team"]: row["kenpom_rank"] for row in kp}
    aliases = _query("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type='team'")
    names = {r["source_name"]: r["canonical_name"] for r in aliases}
    for game in games + scheduled:
        for side in ("away", "home"):
            name = game[f"{side}_team"]
            game[f"{side}_kenpom_rank"] = ranks.get(name, ranks.get(names.get(name)))
        game["kenpom_date"] = kp[0]["ranking_date"] if kp else None
    _attach_watch_options(games + scheduled)
    espn_scored = [game for game in scheduled if game.get("score_source") == "espn"]
    in_progress = [game for game in espn_scored if game.get("score_status") == "in_progress"]
    finals = [game for game in espn_scored if game.get("score_status") != "in_progress"]
    scheduled = [game for game in scheduled if game.get("score_source") != "espn"]
    games.extend(finals)
    return jsonify({"date": target.isoformat(), "games": games, "in_progress": in_progress,
                    "players": players, "scheduled": scheduled})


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
        FROM display_games g WHERE g.gameid = %s ORDER BY date DESC LIMIT 1
    """, (gameid,), one=True)
    if game is None:
        # Live, or final on ESPN before the next-day box score: the schedule row, scored from ESPN below.
        game = _query(f"""
            SELECT s.gameid, s.date, s.season, s.team AS away_team, s.opponent AS home_team,
                   NULL::integer AS away_points, NULL::integer AS home_points,
                   {_logo_sql('s.opponent')} AS home_logo, {_logo_sql('s.team')} AS away_logo,
                   {_schedule_ap_rank_sql('s.team')} AS away_rank, {_schedule_ap_rank_sql('s.opponent')} AS home_rank
            FROM display_schedule s WHERE s.gameid = %s AND s.location = 'away' ORDER BY s.date DESC LIMIT 1
        """, (gameid,), one=True)
        if game is None:
            return jsonify({"error": "Game not found"}), 404
    records = _query("""
        SELECT sides.team,
               COUNT(g.gameid) FILTER (WHERE g.winner = sides.team) AS wins,
               COUNT(g.gameid) FILTER (WHERE g.winner <> sides.team) AS losses
        FROM (SELECT %s AS team UNION ALL SELECT %s AS team) sides
        LEFT JOIN display_games g ON g.season = %s AND g.date < %s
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
    _attach_watch_options([game])
    return jsonify({"game": game, "players": players})


def _pregame_forecast(game):
    """The pregame (prediction, metrics) for a game: cached when available, otherwise computed and stored."""
    from modeling.form_projection import estimate_matchup
    from modeling.game_prediction import (
        get_or_create_metrics,
        get_or_create_prediction,
        matchup_distribution_metrics,
        store_metrics,
    )
    from modeling.data import game_location

    target = date.fromisoformat(str(game["date"])[:10])
    history, net, adjusted_model, kenpom = _prediction_inputs(target.isoformat())
    with closing(get_db_connection()) as connection:
        location = game_location(connection, game["gameid"], game["away_team"], "away")
        if game.get('neutral_site') is True:
            location = 'neutral'
        try:
            prediction = get_or_create_prediction(
                game["away_team"], game["home_team"], target.isoformat(), location,
                connection, history, net, adjusted_model, kenpom_rankings=kenpom,
            )
        except (FileNotFoundError, ClientError, BotoCoreError, OSError):
            connection.rollback()
            try:
                prediction = estimate_matchup(game["away_team"], game["home_team"], location, history)
            except ValueError:
                prediction = _default_game_prediction(game, location, target)
        except (KeyError, IndexError, ValueError):
            connection.rollback()
            prediction = _default_game_prediction(game, location, target)

        metrics = get_or_create_metrics(
            game["away_team"], game["home_team"], target.isoformat(), connection,
            n_samples=PREDICTION_SAMPLES, sims=PREDICTION_SIMS,
            prediction=prediction,
        )
        if metrics is None:
            metrics = matchup_distribution_metrics(prediction, n_samples=PREDICTION_SAMPLES, sims=PREDICTION_SIMS)
            store_metrics(
                game["away_team"], game["home_team"], target.isoformat(), metrics, connection,
                n_samples=PREDICTION_SAMPLES, sims=PREDICTION_SIMS,
                prediction=prediction,
            )

        if globals().get('MODEL_ARCHIVE_READY', False):
            from utility.model_evaluation import archive_pregame
            try:
                archive_pregame(connection, game, prediction)
            except (psycopg2.Error, sqlite3.Error):
                connection.rollback()
                app.logger.exception('Could not archive this pregame forecast')

    return prediction, metrics


@app.get("/api/games/<gameid>/prediction")
def game_prediction(gameid):
    """Return the pregame score distribution and the completed game's outcome."""
    game = _query("""
        SELECT gameid, date, home_team, away_team, home_points, away_points,
               home_rank, away_rank
        FROM display_games WHERE gameid = %s ORDER BY date DESC LIMIT 1
    """, (gameid,), one=True)
    if game is None:
        game = _query("""SELECT gameid, date, season, team AS away_team, opponent AS home_team,
                        team_rank AS away_rank, opponent_rank AS home_rank,
                        NULL::integer AS away_points, NULL::integer AS home_points
                        FROM display_schedule WHERE gameid=%s AND location='away' ORDER BY date DESC LIMIT 1""",
                      (gameid,), one=True)
        if game is None:
            return jsonify({"error": "Game not found"}), 404

    _attach_watch_options([game])

    prediction, metrics = _pregame_forecast(game)

    metrics = apply_ranking_perspective(metrics, game["away_team"], game["home_team"], game.get("away_rank"), game.get("home_rank"))

    from modeling.live_projection import live_projection
    forecast = live_projection(prediction, game, metrics)
    if forecast:
        metrics = apply_ranking_perspective(forecast['metrics'], game['away_team'], game['home_team'], game.get('away_rank'), game.get('home_rank'))
    played = game['away_points'] is not None and game['home_points'] is not None
    live = game.get('score_status') == 'in_progress'
    actual_away = (forecast['away_points'] if forecast else None) if live else game.get('away_points')
    actual_home = (forecast['home_points'] if forecast else None) if live else game.get('home_points')
    actual_winner = (game["away_team"] if actual_away > actual_home else game["home_team"]) if actual_away is not None and actual_home is not None and actual_away != actual_home else None
    margin = abs(actual_away - actual_home) if actual_away is not None and actual_home is not None else None
    favorite = metrics["favorite"]
    underdog = metrics["underdog"]
    return jsonify(_normalize({
        "gameid": game["gameid"],
        "prediction": prediction,
        "live_prediction": forecast['prediction'] if forecast else None,
        "live_projection": {'method': 'gamma_poisson', 'elapsed_minutes': forecast['elapsed_minutes'],
                            'remaining_minutes': forecast['remaining_minutes']} if forecast else None,
        "metrics": metrics,
        "actual": {
            "away_points": actual_away,
            "home_points": actual_home,
            "live_away_points": game.get('away_points') if live else None,
            "live_home_points": game.get('home_points') if live else None,
            "projected": bool(forecast),
            "winner": actual_winner,
            "margin": margin,
            "upset": actual_winner == underdog,
            "blowout": played and margin is not None and margin >= float(metrics["blowout_probability"]["margin"]),
            "favorite": favorite,
            "underdog": underdog,
        },
    }))


def _espn_game_row(gameid):
    """A game's teams, date and ESPN listing (played or scheduled), or None."""
    game = _query("""SELECT gameid, date, home_team, away_team, home_points, away_points
                     FROM display_games WHERE gameid = %s ORDER BY date DESC LIMIT 1""", (gameid,), one=True)
    if game is None:
        game = _query("""SELECT gameid, date, team AS away_team, opponent AS home_team,
                         NULL::integer AS away_points, NULL::integer AS home_points
                         FROM display_schedule WHERE gameid=%s AND location='away' ORDER BY date DESC LIMIT 1""",
                      (gameid,), one=True)
    if game is not None:
        _attach_watch_options([game])
    return game


@app.get("/api/games/<gameid>/win-probability")
def game_win_probability_route(gameid):
    """The away team's win probability after every score change, final or live (refetched every 20 seconds)."""
    from utility.game_win_probability import game_win_probability, stored_prediction
    game = _espn_game_row(gameid)
    if game is None:
        return jsonify({"error": "Game not found"}), 404
    if game.get('espn_status_state') == 'pre':
        return jsonify({"series": None, "reason": "the game has not started"})
    with closing(get_db_connection()) as connection:
        prediction = stored_prediction(connection, game)
    if prediction is None:
        prediction, _ = _pregame_forecast(game)
    with closing(get_db_connection()) as connection:
        series, reason = game_win_probability(connection, game, prediction, market=True)
    return jsonify(_normalize({"series": series, "reason": reason}))


@app.get("/api/games/<gameid>/context")
def game_context_route(gameid):
    """The game beside our forecast: market lines, T-Rank, Kalshi, travel and rest, and the officials (all optional)."""
    from utility.game_context import game_context
    game = _espn_game_row(gameid)
    if game is None:
        return jsonify({"error": "Game not found"}), 404
    game['season'] = game.get('season') or get_season(date.fromisoformat(str(game['date'])[:10]))
    prediction, metrics = _pregame_forecast(game)
    live = game.get('espn_status_state') == 'in'
    with closing(get_db_connection()) as connection:
        context = game_context(connection, game, prediction, metrics, kalshi=True, live=live)
    return jsonify(_normalize({"gameid": game["gameid"], "away_team": game["away_team"], "home_team": game["home_team"],
                               "live": live, **context}))


@app.get("/api/games/<gameid>/live")
def game_live(gameid):
    """ESPN's view of a game: status, line score, team stats, box score and recent plays (live: 20-second cache)."""
    from utility.espn_game_center import game_center
    from utility.game_win_probability import espn_game
    game = _espn_game_row(gameid)
    if game is None:
        return jsonify({"error": "Game not found"}), 404
    if game.get('espn_status_state') == 'pre':
        return jsonify({"center": None, "reason": "the game has not started"})
    with closing(get_db_connection()) as connection:
        context, reason = espn_game(connection, game)
    if context is None:
        return jsonify({"center": None, "reason": reason})
    return jsonify(_normalize({"center": game_center(context, game["away_team"], game["home_team"]), "reason": None}))


def _pregame_keys(game, base):
    """Pivot's keys to the game before tipoff, as comments; [] when the season numbers aren't there yet."""
    from utility.game_win_probability import espn_game
    from utility.pivot_analytics import keys_to_game, season_context
    from utility.pivot_live import pregame_context, pregame_keys
    try:
        with closing(get_db_connection()) as connection:
            context, _ = espn_game(connection, game)
        names, espn_sides, roster = pregame_context(context, game["away_team"], game["home_team"])
        with closing(get_db_connection()) as connection:
            season = season_context(connection, base, espn_sides, roster)
        comments = pregame_keys(keys_to_game(season, names), names)
    except Exception:  # noqa: BLE001 - the panel still says when the game starts
        app.logger.exception("Pivot pregame keys failed for %s", base["gameid"])
        comments = []
    setting = _pivot_setting(game)
    if setting:
        from utility.pivot_live import setting_comment
        comments.append(setting_comment(setting))
    return comments


def _pivot_setting(game):
    """Pivot's "The setting" items from stored context (no live fetches); [] when there is none or it fails."""
    from utility.game_context import game_context, setting_items
    try:
        prediction, metrics = _pregame_forecast(game)
        with closing(get_db_connection()) as connection:
            context = game_context(connection, dict(game, season=game.get('season') or get_season(date.fromisoformat(str(game['date'])[:10]))),
                                   prediction, metrics, kalshi=False)
        return setting_items(context, game['away_team'], game['home_team'])
    except Exception:  # noqa: BLE001 - extra context only
        app.logger.exception("Pivot setting failed for %s", game.get("gameid"))
        return []


@app.get("/api/games/<gameid>/pivot-live")
def game_pivot_live(gameid):
    """Watch with Pivot: the play-by-play on a wall-clock timeline, with Pivot's comments (live: 20-second cache)."""
    from utility.game_win_probability import espn_game, stored_prediction
    from utility.game_assessment_context import _mappings, _prediction_teams
    from utility.game_broadcasts import alias_index
    from utility.pivot_live import watch_feed
    game = _espn_game_row(gameid)
    if game is None:
        return jsonify({"error": "Game not found"}), 404
    base = dict(gameid=gameid, away_team=game["away_team"], home_team=game["home_team"], date=str(game["date"])[:10],
                neutral_site=game.get("neutral_site") is True)
    if game.get('espn_status_state') == 'pre':
        return jsonify(_normalize({"feed": None, "game": base, "reason": "the game has not started",
                                   "scheduled_at": game.get('espn_scheduled_at'), "keys": _pregame_keys(game, base)}))
    with closing(get_db_connection()) as connection:
        prediction = stored_prediction(connection, game)
    if prediction is None:
        forecast, _ = _pregame_forecast(game)
        with closing(get_db_connection()) as connection:
            prediction = _prediction_teams(forecast, base, alias_index(_mappings(connection))) if forecast else None
    with closing(get_db_connection()) as connection:
        context, reason = espn_game(connection, game)
    if context is None:
        return jsonify({"feed": None, "game": base, "reason": reason})
    season = None
    try:  # Season averages and KenPom (games before this one); the feed works without them.
        from utility.espn_game_center import _players, _teams
        from utility.pivot_analytics import season_context
        teams, side_of = _teams(context['payload'], context['mapped'], game["away_team"], game["home_team"])
        _players(context['payload'], teams, side_of)
        roster = {player['id']: dict(name=player['name'], side=side) for side, team in teams.items()
                  for player in team.get('players') or [] if player.get('id')}
        with closing(get_db_connection()) as connection:
            season = season_context(connection, base, context['mapped'].get('ids') or {}, roster)
    except Exception:  # noqa: BLE001 - extra context only
        app.logger.exception("Pivot season context failed for %s", gameid)
    if prediction:  # Pivot's win probability starts from the betting market too, when a pregame line is stored.
        from utility.game_win_probability import market_anchor
        with closing(get_db_connection()) as connection:
            prediction, _ = market_anchor(connection, prediction, base, context.get('event_id'))
    feed = watch_feed(context, game["away_team"], game["home_team"], prediction, season, setting=_pivot_setting(game))
    if not feed['events'] and not context['live'] and game.get('espn_status_state') == 'post':
        return jsonify({"feed": None, "game": base, "reason": "ESPN has no play-by-play for this game"})
    return jsonify(_normalize({"feed": feed, "game": base, "reason": None}))



@app.get("/api/team-colors")
def team_colors_route():
    """ESPN primary and secondary colors for every team we have games for (the frontend picks matchup pairs)."""
    from utility.team_colors import team_colors

    def names():
        rows = _query("""SELECT away_team AS team FROM display_games UNION SELECT home_team FROM display_games
                         UNION SELECT team FROM display_schedule""")
        return sorted({row["team"] for row in rows if row.get("team")})
    with closing(get_db_connection()) as connection:
        return jsonify({"teams": team_colors(connection, names)})

def _attach_ap_ranks(rows):
    """Sets ``away_rank`` and ``home_rank`` on game rows (``date``, ``away_team``, ``home_team``) from the latest AP
    poll on or before each game's date: the same answer as ``_ap_rank_sql``, with one query for all the rows."""
    if not rows:
        return rows
    dates = [date.fromisoformat(str(row["date"])[:10]) for row in rows]
    polls = _query("""SELECT a.poll_id, a.poll_date::date AS poll_date, a.rank,
            COALESCE(nm.canonical_name, REPLACE(a.team, '–', '-')) AS team
        FROM ap_polls a
        LEFT JOIN name_mappings nm ON nm.mapping_type = 'team' AND nm.source = 'ap' AND nm.source_name = a.team
        WHERE a.poll_date::date <= %s AND a.poll_date::date >= %s""",
        (max(dates), min(dates) - timedelta(days=400)))
    logo_names = {row["source_name"]: row["canonical_name"] for row in _query(
        "SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type = 'team' AND source = 'logo'")}
    ranks, order = {}, {}
    for row in polls:
        ranks.setdefault(row["poll_id"], {}).setdefault(row["team"], row["rank"])
        order[row["poll_id"]] = date.fromisoformat(str(row["poll_date"])[:10])
    ordered = sorted(order.items(), key=lambda item: (item[1], item[0]))
    poll_dates = [day for _, day in ordered]
    from bisect import bisect_right

    def canonical(team):
        team = (team or "").replace("–", "-")
        return logo_names.get(team, team)
    for row, day in zip(rows, dates):
        index = bisect_right(poll_dates, day) - 1
        poll = ranks.get(ordered[index][0], {}) if index >= 0 else {}
        row["away_rank"] = poll.get(canonical(row["away_team"]))
        row["home_rank"] = poll.get(canonical(row["home_team"]))
    return rows


@app.get("/api/model/evaluation")
def model_evaluation():
    from utility.model_evaluation import evaluate
    cutoff = min(_as_of_arg() or arizona_today(), arizona_today())
    season = request.args.get('season') or get_season(cutoff)
    try:
        year = int(season[:4])
        if season != f'{year}-{str(year + 1)[-2:]}':
            raise ValueError
    except (ValueError, TypeError):
        return jsonify({'error': 'season must use YYYY-YY format'}), 400
    cohort = request.args.get('cohort', 'all')
    if cohort not in {'all', 'pregame'}:
        return jsonify({'error': 'Unknown evaluation cohort'}), 400
    start = date(year, 10, 1)
    games = _query('''SELECT gameid,date,away_team,home_team,away_points,home_points,away_rank,home_rank
        FROM display_games WHERE season=%s AND date<=%s''', (season, cutoff))
    tables = _query("""SELECT to_regclass('game_broadcasts') AS broadcasts,
        to_regclass('model_prediction_archive') AS archive,
        to_regclass('game_point_predictions') AS predictions""", one=True)
    if tables['broadcasts']:
        # Ranks are attached in Python: a per-row AP subquery here took about nine seconds for a season of finals.
        games.extend(_attach_ap_ranks(_query('''SELECT source_event_id AS gameid,game_date AS date,
            away_team,home_team,away_points,home_points,'espn'::text AS score_source
            FROM display_broadcasts b WHERE season=%s AND game_date<=%s
            AND (to_jsonb(b)->>'is_final')::boolean IS TRUE''', (season, cutoff))))
    forecasts = []
    if tables['archive']:
        forecasts.extend(_query('''SELECT game_date,prediction_json,TRUE AS verified_pregame
            FROM model_prediction_archive WHERE game_date BETWEEN %s AND %s
            AND captured_at < scheduled_at ORDER BY captured_at''', (start, cutoff)))
    if tables['predictions'] and cohort == 'all':
        forecasts.extend(_query('''SELECT gamedate AS game_date,prediction_json,FALSE AS verified_pregame
            FROM game_point_predictions WHERE gamedate BETWEEN %s AND %s ORDER BY created_at DESC''', (start, cutoff)))
    mappings = _query("SELECT source_name,canonical_name FROM name_mappings WHERE mapping_type='team'")
    result = evaluate(games, forecasts, mappings, cohort, lines=_closing_lines(start, cutoff))
    result.update(season=season, through_date=cutoff.isoformat(), cohort=cohort,
                  archive_available=bool(tables['archive']))
    return jsonify(_normalize(result))


def _closing_lines(start, end):
    """``(game_date, consensus)`` for every ESPN event with stored market lines in the date range."""
    from utility.market_lines import consensus
    if not _query("SELECT to_regclass('market_lines') AS ready", one=True)['ready']:
        return []
    rows = _query("""SELECT m.*, b.game_date AS listing_date FROM market_lines m
        JOIN game_broadcasts b ON b.source = 'espn' AND b.source_event_id = m.espn_event_id
        WHERE b.game_date BETWEEN %s AND %s""", (start, end))
    events = {}
    for row in rows:
        events.setdefault(row['espn_event_id'], []).append(row)
    return [(group[0]['listing_date'], consensus(group)) for group in events.values()]


_ASSESSMENT_JOB_ID = re.compile(r'[0-9a-f]{32}')


def _assessments_ready():
    if not globals().get('ASSESSMENTS_READY', False):
        return jsonify({'error': 'Postgame assessments are not installed. Restart the API to run the migration.',
                        'code': 'not_installed'}), 503
    return None


@app.get('/api/assessments/status')
def assessment_status():
    """Local model availability for the companion's empty/unavailable states."""
    from utility import assessment_jobs
    from utility.claude_provider import DEEP_MODEL, STANDARD_MODEL, provider_status
    worker = os.getenv('GAME_ASSESSMENT_WORKER_ENABLED', '1').lower() not in {'0', 'false', 'no'}
    active = spend = None
    if globals().get('ASSESSMENTS_READY', False):
        with query_connection() as connection:
            active = assessment_jobs.active_count(connection)
            spend = assessment_jobs.month_spend(connection)
    return jsonify({'installed': globals().get('ASSESSMENTS_READY', False), 'worker_enabled': worker,
                    'model': STANDARD_MODEL, 'deep_model': DEEP_MODEL, 'provider': provider_status(),
                    'spend': spend, 'queue': {'active': active, 'limit': assessment_jobs.MAX_ACTIVE}})


@app.get('/api/assessments/spend')
def assessment_spend():
    """This month's Claude spend and report counts by model."""
    from utility import assessment_jobs
    unavailable = _assessments_ready()
    if unavailable:
        return unavailable
    with query_connection() as connection:
        return jsonify(assessment_jobs.month_spend(connection))


@app.post('/api/assessments')
def create_assessment():
    """Ask Pivot a question about one completed game (a background job, answered read-only from the game's evidence).

    A question is required: Pivot answers questions; each game's report is built automatically for the booklet.
    """
    from utility import assessment_jobs
    from utility.claude_provider import BudgetExceeded
    from utility.game_assessment import ContextUnavailable
    unavailable = _assessments_ready()
    if unavailable:
        return unavailable
    payload = request.get_json(silent=True) or {}
    gameid, question = payload.get('gameid'), payload.get('question')
    if not isinstance(gameid, (str, int)) or not str(gameid).strip() or len(str(gameid)) > 120:
        return jsonify({'error': 'gameid is required'}), 400
    if not isinstance(question, str) or not question.strip():
        return jsonify({'error': 'Ask Pivot a question about this game.', 'code': 'question_required'}), 400
    with query_connection() as connection:
        try:
            job, created = assessment_jobs.create_or_reuse(connection, str(gameid), question,
                                                           regenerate=payload.get('regenerate') is True, deep=False)
        except BudgetExceeded as error:
            connection.rollback()
            return jsonify({'error': error.message, 'code': error.code}), 429
        except ContextUnavailable as error:
            connection.rollback()
            status = 404 if error.code == 'game_not_found' else 409
            return jsonify({'error': error.message, 'code': error.code}), status
        except assessment_jobs.QueueFull as error:
            return jsonify({'error': str(error), 'code': 'queue_full'}), 429
        except ValueError as error:
            return jsonify({'error': str(error), 'code': 'invalid_question'}), 400
    return jsonify({'job': assessment_jobs.public_job(job), 'created': created}), 202 if created else 200


@app.get('/api/assessments')
def latest_assessment():
    from utility import assessment_jobs
    unavailable = _assessments_ready()
    if unavailable:
        return unavailable
    gameid = request.args.get('gameid', '')[:120]
    if not gameid:
        return jsonify({'error': 'gameid is required'}), 400
    with query_connection() as connection:
        job = assessment_jobs.latest_for_game(connection, gameid)
    return jsonify({'job': assessment_jobs.public_job(job)})


@app.get('/api/booklet')
def booklet_index():
    """The season's Analytics booklet: one chapter per team, each game owned by one chapter."""
    from utility.analytics import archive
    season = (request.args.get('season') or '').strip()
    if not season or len(season) > 10:
        return jsonify({'error': 'season is required, e.g. 2026-27'}), 400
    from utility.game_assessment_context import _resolver
    with query_connection() as connection:
        division_one = archive.division_one_teams(connection, season) or None
        resolve = _resolver(connection, season)
    from utility.booklet_worker import updater_status
    with closing(archive.connect()) as connection:
        book = archive.index(connection, season, division_one, resolve)
    book['auto_build'] = updater_status(season, get_season(arizona_today()))
    return jsonify(book)


@app.get('/api/booklet/team')
def booklet_team():
    """One chapter's season summary, from every saved page the team played in."""
    from utility.analytics import archive
    season, team = (request.args.get('season') or '').strip(), (request.args.get('team') or '').strip()
    if not season or not team or len(team) > 80:
        return jsonify({'error': 'season and team are required'}), 400
    from utility.analytics import profile
    with query_connection() as connection:
        kenpom = archive.latest_kenpom(connection, season, team)
        context = _booklet_context(connection, season)
    with closing(archive.connect()) as connection:
        summary = archive.team_summary(connection, season, team)
        summary['profile'] = profile.team_profile(connection, season, team, kenpom=kenpom, **context)
    summary['kenpom'] = kenpom
    return jsonify(summary)


_BOOKLET_CONTEXT = {}


def _booklet_context(connection, season):
    """D-I membership, name resolver and current KenPom ranks for profiles; cached ten minutes (an export asks 365 times)."""
    import time
    from utility.analytics import archive
    from utility.game_assessment_context import _resolver
    cached = _BOOKLET_CONTEXT.get(season)
    if cached and time.monotonic() - cached[0] < 600:
        return cached[1]
    context = dict(division_one=archive.division_one_teams(connection, season) or None, resolve=_resolver(connection, season),
                   ranks=archive.kenpom_ranks(connection, season))
    _BOOKLET_CONTEXT[season] = (time.monotonic(), context)
    return context


BOOK_DIR = Path(__file__).resolve().parent / '.local' / 'booklets'


def _book_paths(season, letter=None):
    """(pdf, status file) for the full book or a letter book (teams starting with ``letter``)."""
    if not re.fullmatch(r'\d{4}-\d{2}', season or '') or (letter and not re.fullmatch(r'[A-Z]', letter)):
        return None
    suffix = f'-{letter}' if letter else ''
    return BOOK_DIR / f'analytics-booklet-{season}{suffix}.pdf', BOOK_DIR / f'export-{season}{suffix}.json'


def _book_folder(season):
    """The full book is a folder of letter books in the user's Downloads."""
    return Path.home() / 'Downloads' / f'Courtside Analytics booklet {season}'


def _book_letter(value):
    value = (value or '').strip().upper()
    return value or None


def _book_status(season, letter=None):
    paths = _book_paths(season, letter)
    if not paths:
        return None
    pdf, status_file = paths
    try:
        status = json.loads(status_file.read_text())
    except (OSError, ValueError):
        status = {'state': 'idle'}
    if status.get('state') in ('starting', 'rendering', 'assembling'):
        try:
            os.kill(int(status.get('pid') or 0), 0)
        except (OSError, ValueError):
            if status.get('state') != 'starting' or not status.get('pid'):
                status = dict(status, state='failed', error='The export stopped before it finished. Start it again.')
    done = status.get('state') == 'done'
    if letter:
        status['file_ready'] = pdf.exists() and done
    else:
        folder = _book_folder(season)
        status['folder_ready'] = done and status.get('folder') == str(folder) and folder.is_dir()
        status['folder'] = str(folder)
        status['file_ready'] = False
    status['letter'] = letter
    return status


def _book_busy():
    """Another export already running (any scope): one at a time keeps the machine responsive."""
    for status_file in BOOK_DIR.glob('export-*.json'):
        match = re.fullmatch(r'export-(\d{4}-\d{2})(?:-([A-Z]))?', status_file.stem)
        if not match:
            continue
        status = _book_status(match.group(1), match.group(2))
        if status and status.get('state') in ('starting', 'rendering', 'assembling'):
            return status
    return None


@app.post('/api/booklet/export')
def booklet_export_start():
    """Export a letter book as one PDF, or the full book as a Downloads folder of letter books, in the background."""
    import subprocess
    payload = request.get_json(silent=True) or {}
    season, letter = (payload.get('season') or '').strip(), _book_letter(payload.get('letter'))
    paths = _book_paths(season, letter)
    if not paths:
        return jsonify({'error': 'season must look like 2026-27 and letter must be A-Z'}), 400
    busy = _book_busy()
    if busy:
        return jsonify(dict(busy, error='Another book is being built. Try again when it finishes.')), 409
    pdf, status_file = paths
    BOOK_DIR.mkdir(parents=True, exist_ok=True)
    frontend = Path(__file__).resolve().parent / 'frontend'
    api_base = f"http://127.0.0.1:{request.environ.get('SERVER_PORT') or os.getenv('PORT', '4000')}/api"
    command = ['node', 'scripts/export-book.mjs', '--season', season, '--api', api_base, '--progress', str(status_file)]
    command += ['--letter', letter, '--out', str(pdf)] if letter else ['--split-dir', str(_book_folder(season))]
    log = open(status_file.with_suffix('.log'), 'w')
    process = subprocess.Popen(command, cwd=frontend, stdout=log, stderr=log, start_new_session=True)
    status_file.write_text(json.dumps({'state': 'starting', 'season': season, 'pid': process.pid}))
    return jsonify({'state': 'starting', 'season': season, 'letter': letter}), 202


@app.get('/api/booklet/export')
def booklet_export_status():
    status = _book_status((request.args.get('season') or '').strip(), _book_letter(request.args.get('letter')))
    if status is None:
        return jsonify({'error': 'season must look like 2026-27 and letter must be A-Z'}), 400
    return jsonify(status)


@app.get('/api/booklet/export/file')
def booklet_export_file():
    from flask import send_file
    season, letter = (request.args.get('season') or '').strip(), _book_letter(request.args.get('letter'))
    paths = _book_paths(season, letter)
    if not paths or not paths[0].exists():
        return jsonify({'error': 'No exported book for this choice yet'}), 404
    name = f"Courtside Analytics booklet {season}{f' - Teams {letter}' if letter else ''}.pdf"
    return send_file(paths[0], mimetype='application/pdf', as_attachment=True, download_name=name)


@app.post('/api/booklet/export/reveal')
def booklet_export_reveal():
    """Open the full book's Downloads folder in Finder."""
    import subprocess
    import sys
    season = ((request.get_json(silent=True) or {}).get('season') or '').strip()
    if not _book_paths(season):
        return jsonify({'error': 'season must look like 2026-27'}), 400
    folder = _book_folder(season)
    if not folder.is_dir():
        return jsonify({'error': 'The book folder is not there yet. Export the full book first.'}), 404
    if sys.platform == 'darwin':
        subprocess.Popen(['open', str(folder)])
    return jsonify({'folder': str(folder)})


@app.get('/api/booklet/page/<gameid>')
def booklet_page(gameid):
    """One game's automatic report (its saved Analytics page). Pivot's answers are read-only and are not part of it."""
    from utility.analytics import archive
    with closing(archive.connect()) as connection:
        page = archive.page(connection, gameid)
    if not page:
        return jsonify({'error': 'No saved Analytics page for this game'}), 404
    page['watch'] = None
    try:
        from utility.game_assessment_context import _listing, _mappings
        from utility.game_broadcasts import alias_index
        with query_connection() as connection:
            listing = _listing(connection, page['game_date'], page['away_team'], page['home_team'], alias_index(_mappings(connection)))
        if listing:
            broadcasts = listing.get('broadcasts')
            if isinstance(broadcasts, str):
                broadcasts = json.loads(broadcasts or '[]')
            page['watch'] = dict(broadcasts=broadcasts or [], venue_name=listing.get('venue_name'),
                                 scheduled_at=listing.get('scheduled_at'), neutral_site=listing.get('neutral_site'),
                                 source_url=listing.get('source_url'))
    except Exception:  # noqa: BLE001 - watch info is optional on a booklet page
        app.logger.exception('Could not load watch info for %s', gameid)
    page['win_probability'] = None
    try:  # Only a forecast already on file: computing one per page would stall a full-book export.
        from utility.game_win_probability import game_win_probability, stored_prediction
        game = dict(gameid=gameid, date=page['game_date'], away_team=page['away_team'], home_team=page['home_team'])
        with query_connection() as connection:
            page['win_probability'], _ = game_win_probability(connection, game, stored_prediction(connection, game))
    except Exception:  # noqa: BLE001 - the chart is optional on a booklet page
        app.logger.exception('Could not build win probability for %s', gameid)
    return jsonify(dict(page, report=None))


@app.get('/api/assessments/<job_id>')
def assessment_job(job_id):
    from utility import assessment_jobs
    unavailable = _assessments_ready()
    if unavailable:
        return unavailable
    if not _ASSESSMENT_JOB_ID.fullmatch(job_id):
        return jsonify({'error': 'Assessment not found'}), 404
    with query_connection() as connection:
        job = assessment_jobs.get_job(connection, job_id)
    if job is None:
        return jsonify({'error': 'Assessment not found', 'code': 'job_not_found'}), 404
    return jsonify({'job': assessment_jobs.public_job(job)})


@app.post('/api/assessments/<job_id>/cancel')
def cancel_assessment(job_id):
    from utility import assessment_jobs
    unavailable = _assessments_ready()
    if unavailable:
        return unavailable
    if not _ASSESSMENT_JOB_ID.fullmatch(job_id):
        return jsonify({'error': 'Assessment not found'}), 404
    with query_connection() as connection:
        cancelled = assessment_jobs.cancel(connection, job_id)
        job = assessment_jobs.get_job(connection, job_id)
    if job is None:
        return jsonify({'error': 'Assessment not found', 'code': 'job_not_found'}), 404
    if not cancelled:
        return jsonify({'error': 'Only queued assessments can be cancelled.', 'code': 'not_cancellable',
                        'job': assessment_jobs.public_job(job)}), 409
    return jsonify({'job': assessment_jobs.public_job(job)})


@app.get('/api/espn/status')
def espn_polling_status():
    from utility.espn_poller import polling_status
    try:
        response = jsonify(polling_status())
    except (psycopg2.Error, sqlite3.Error):
        response = jsonify({'error': 'ESPN polling status unavailable'})
        response.status_code = 503
    response.headers['Cache-Control'] = 'no-store'
    return response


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


def _mark_neutral_sites(games, season, cutoff):
    """Sets ``location`` to "neutral" on matchup rows ESPN lists at a neutral site (box scores record every game as
    home or away)."""
    if not games or not _query("SELECT to_regclass('game_broadcasts') AS t", one=True)["t"]:
        return
    from utility.game_broadcasts import alias_index, pair_matches
    by_date = {}
    for row in _query("""SELECT game_date, away_team, home_team FROM game_broadcasts b
                         WHERE season=%s AND (to_jsonb(b)->>'neutral_site')::boolean IS TRUE
                             AND game_date<=%s""", (season, cutoff)):
        by_date.setdefault(str(row["game_date"])[:10], []).append(row)
    if not by_date:
        return
    index = alias_index(_query("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type='team'"))
    for game in games:
        if any(pair_matches(game["team"], game["opponent"], row["away_team"], row["home_team"], index)
               for row in by_date.get(str(game["date"])[:10], [])):
            game["location"] = "neutral"


@app.get("/api/teams/<path:team>/analytics")
def team_advanced_analytics(team):
    as_of = _as_of_arg() or date.today()
    season = get_season(as_of)
    profile = _query(f"""
        SELECT c.team, c.conference, {_logo_sql('c.team')} AS logo_url
        FROM conferences c CROSS JOIN (SELECT %s::text AS team) requested
        WHERE c.season = %s AND {_conference_team_match_sql('c', 'requested.team')}
        ORDER BY c.team LIMIT 1
    """, (team, season), one=True)
    if profile is None:
        return jsonify({"error": "Team not found in the selected season"}), 404
    games = _query(f"""
        SELECT m.*, {_ap_rank_sql('m.team', 'm.date')} AS historical_team_rank,
               {_ap_rank_sql('m.opponent', 'm.date')} AS historical_opponent_rank
        FROM matchups m CROSS JOIN (SELECT %s::text AS team) requested
        WHERE {_conference_team_match_sql('m', 'requested.team')}
          AND m.season = %s AND m.date <= %s
          AND m.team_pts IS NOT NULL AND m.opponent_pts IS NOT NULL
        ORDER BY m.date, m.gameid
    """, (profile["team"], season, as_of))
    _mark_neutral_sites(games, season, as_of)
    columns = [f"{side}_{stat}" for side in ("team", "opponent") for stat in FACTOR_STATS]
    totals = {column: sum(float(g[column]) for g in games) if games and all(g.get(column) is not None for g in games) else None
              for column in columns}
    totals["games"] = len(games)
    aggregate = ", ".join(f"CASE WHEN COUNT(m.{col}) = COUNT(*) THEN SUM(m.{col}) END AS {col}" for col in columns)
    combined = ", ".join(f"CASE WHEN COUNT(t.{col}) = COUNT(*) THEN SUM(t.{col}) END AS {col}" for col in columns)
    cohort = _query(f"""
        WITH totals AS (
            SELECT m.team, COUNT(*) AS games, {aggregate}
            FROM matchups m
            WHERE m.season = %s AND m.date <= %s
              AND m.team_pts IS NOT NULL AND m.opponent_pts IS NOT NULL
            GROUP BY m.team
        )
        SELECT c.team, SUM(t.games) AS games, {combined}
        FROM totals t JOIN conferences c
          ON c.season = %s AND {_conference_team_match_sql('c', 't.team')}
        WHERE c.conference <> 'Not D1'
        GROUP BY c.team
    """, (season, as_of, season)) if games else []
    sums = ", ".join(f"SUM(pb.{stat}) AS {stat}" for stat in ("pts", "ast", "trb", "mp", "fg3m"))
    players = _query(f"""
        SELECT pb.player, pb.team, COUNT(DISTINCT pb.gameid) AS gp,
               ARRAY_AGG(DISTINCT pb.gameid) AS game_ids, {sums},
               {_player_photo_sql('pb.player', 'pb.team')} AS photo_url
        FROM players_box pb JOIN display_games g ON g.gameid = pb.gameid
        CROSS JOIN (SELECT %s::text AS team) requested
        WHERE {_conference_team_match_sql('pb', 'requested.team')} AND g.season = %s
          AND g.date <= %s AND pb.player <> 'School Totals'
        GROUP BY pb.player, pb.team
    """, (profile["team"], season, as_of)) if games else []
    return jsonify(_normalize({"profile": profile, "season": season, "as_of": as_of,
        "games": len(games), "four_factors": factor_profile(totals, cohort),
        "concentration": concentration(players), "resilience": resilience(games),
        "player_games": len({gameid for row in players for gameid in row["game_ids"]})}))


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
        FROM players_box pb JOIN display_games g ON g.gameid = pb.gameid
        WHERE g.season = %s AND pb.date <= %s AND pb.player <> 'School Totals'
        GROUP BY pb.player, pb.team
    """, (prior, as_of))
    aliases = _query("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type = 'team'")
    result = build_transition(profile["team"], season,
        [row for row in rosters if row["season"] == season],
        [row for row in rosters if row["season"] == prior], prior_stats,
        [(row["source_name"], row["canonical_name"]) for row in aliases])
    result.update(profile=profile, as_of=as_of.isoformat(), recruiting_class=None)
    if _query("SELECT to_regclass('recruits') AS recruits", one=True)["recruits"]:
        class_year = freshman_class_year(season)
        recruits = _query("SELECT * FROM recruits WHERE class_year = %s", (class_year,))
        # The importer stores commitments under the site's team names.
        match_recruits(result["freshmen"], recruits, lambda team: team == profile["team"])
        rankings = _class_rankings(recruits, season)
        ranked = next((row for row in rankings if row["team"] == profile["team"]), None)
        result["recruiting_class"] = {"class_year": class_year, "rank": ranked["rank"] if ranked else None,
                                      "ranked_teams": len(rankings),
                                      "points": ranked["points"] if ranked else None,
                                      "conference": ranked["conference"] if ranked else None,
                                      "conference_rank": ranked["conference_rank"] if ranked else None,
                                      "conference_teams": ranked["conference_teams"] if ranked else None,
                                      "ranked_commits": sum(row.get("committed_team") == profile["team"] and bool(row.get("national_rank")) for row in recruits)}
    return jsonify(result)


def _scouting_tables():
    return _query("""SELECT to_regclass('recruits') AS recruits, to_regclass('recruiting_class_ranks') AS classes,
        to_regclass('nba_mock_draft') AS mock""", one=True)


def _class_rankings(recruits, season):
    """Points-based national and conference class rankings (see utility.recruiting.rank_classes)."""
    conferences = {row["team"]: row["conference"] for row in _query("SELECT team, conference FROM conferences WHERE season = %s", (season,))}
    return rank_classes(recruits, conferences.get)


def _recruiting_class_arg():
    classes = [row["class_year"] for row in _query("SELECT DISTINCT class_year FROM recruits ORDER BY class_year DESC")]
    requested = request.args.get("class", type=int)
    return (requested if requested in classes else classes[0] if classes else None), classes


@app.get("/api/scouting/recruits")
def scouting_recruits():
    if not _scouting_tables()["recruits"]:
        return jsonify({"class_year": None, "classes": [], "recruits": []})
    class_year, classes = _recruiting_class_arg()
    rows = _query(f"""
        SELECT r.*, COALESCE({_logo_sql('r.committed_team')}, r.committed_logo_url) AS team_logo_url
        FROM recruits r WHERE r.class_year = %s AND r.national_rank IS NOT NULL ORDER BY r.national_rank
    """, (class_year,))
    # A class that has enrolled is on college rosters, which carry Sports Reference photo IDs.
    roster = _query("SELECT team, player, player_id FROM team_season_roster WHERE season = %s",
                    (f"{class_year}-{str(class_year + 1)[-2:]}",))
    attach_roster_photos(rows, roster, photo_url)
    return jsonify({"class_year": class_year, "classes": classes, "recruits": rows,
                    "fetched_at": max((row["fetched_at"] or "" for row in rows), default=None)})


@app.get("/api/scouting/classes")
def scouting_classes():
    if not _scouting_tables()["recruits"]:
        return jsonify({"class_year": None, "classes": [], "teams": [], "conferences": []})
    class_year, classes = _recruiting_class_arg()
    recruits = _query(f"""SELECT r.player, r.national_rank, r.position, r.stars, r.grade, r.committed_team, r.fetched_at,
        COALESCE({_logo_sql('r.committed_team')}, r.committed_logo_url) AS team_logo_url
        FROM recruits r WHERE r.class_year = %s AND r.committed_team IS NOT NULL""", (class_year,))
    teams = _class_rankings(recruits, _conference_season_sql().strip("'"))
    for team in teams:
        team["logo_url"] = team["commits"][0]["team_logo_url"]
        team["commits"] = [{key: row[key] for key in ("player", "national_rank", "position", "stars", "grade")} for row in team["commits"]]
    return jsonify({"class_year": class_year, "classes": classes, "teams": teams,
                    "conferences": sorted({team["conference"] for team in teams if team["conference"]}),
                    "fetched_at": max((row["fetched_at"] or "" for row in recruits), default=None)})


@app.get("/api/scouting/mock-draft")
def scouting_mock_draft():
    if not _scouting_tables()["mock"]:
        return jsonify({"picks": []})
    season = get_season(date.today())
    picks = _query(f"""
        SELECT m.*, {_logo_sql('m.college_team')} AS college_logo_url,
               {_player_photo_sql('m.player', 'm.college_team', "'" + season + "'")} AS photo_url
        FROM nba_mock_draft m WHERE m.source = 'tankathon' ORDER BY m.pick
    """)
    for pick in picks:
        stats = pick.get("stats")
        pick["stats"] = json.loads(stats) if isinstance(stats, str) else stats or {}
    return jsonify({"picks": picks, "draft_year": picks[0]["draft_year"] if picks else None,
                    "source_updated_at": picks[0]["source_updated_at"] if picks else None,
                    "source_url": "https://www.tankathon.com/mock_draft"})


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
        FROM display_games g CROSS JOIN (SELECT %s::text AS team) requested
        WHERE ({_conference_team_match_sql('requested', 'g.home_team')}
            OR {_conference_team_match_sql('requested', 'g.away_team')})
          AND g.date <= {cutoff} AND g.season = {season_at_cutoff}
        ORDER BY g.date DESC LIMIT 10
    """, (team,))
    upcoming = _query(f"""
        SELECT s.date, s.gameid, s.team, s.opponent, s.location, s.team_rank, s.opponent_rank,
               {_logo_sql('s.opponent')} AS opponent_logo
        FROM display_schedule s CROSS JOIN (SELECT %s::text AS team) requested
        WHERE {_conference_team_match_sql('s', 'requested.team')} AND s.date > {cutoff}
          AND s.season = {season_at_cutoff}
        ORDER BY s.date LIMIT 12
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
          AND pb.gameid IN (SELECT gameid FROM display_games WHERE season = {season_at_cutoff})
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
        # Box scores and the roster spell some names differently ("Obinna Ekezie Jr." against "Obinna Ekezie"):
        # match on the name without accents, punctuation or a generational suffix when the exact name misses.
        from utility.player_identity import identity_key

        def loose(name):
            parts = list(identity_key(name))
            while len(parts) > 1 and parts[-1] in {"jr", "sr", "ii", "iii", "iv", "v"}:
                parts.pop()
            return tuple(parts)

        production = {row["player"]: row for row in roster}
        loose_production = {}
        for row in roster:
            loose_production.setdefault(loose(row["player"]), []).append(row)
        def produced(name):
            if name in production:
                return production[name]
            matches = loose_production.get(loose(name), [])
            return matches[0] if len(matches) == 1 else {}
        roster = [{"gp": 0, "pts": None, "trb": None, "ast": None, "scoring_rank": None,
                   **produced(row["player"]), **row} for row in official_roster]
        roster.sort(key=lambda row: (row["pts"] is None, -(row["pts"] or 0), row["player"]))
    for row in upcoming:
        row["away_team"] = row["team"] if row["location"] == "away" else row["opponent"]
        row["home_team"] = row["opponent"] if row["location"] == "away" else row["team"]
    upcoming = _dedupe_schedule(upcoming)[:8]
    _attach_watch_options(recent + upcoming)
    record_cutoff = min(_as_of_arg() or arizona_today(), arizona_today())
    record = next((row for row in _season_standings(get_season(record_cutoff), record_cutoff)
                   if row["team"] == team_row["team"]), None)
    return jsonify({"team": team_row, "stats": stats, "stat_ranks": stat_ranks, "recent_games": recent,
                    "upcoming_games": upcoming, "roster": roster,
                    "record": {"wins": record["wins"], "losses": record["losses"],
                               "as_of": record_cutoff.isoformat()} if record else None})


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
        JOIN display_games g ON g.gameid = pb.gameid
        LEFT JOIN {_conference_source_sql('c')}
              ON c.season = g.season AND c.source_team = REPLACE(pb.team, '–', '-')
        WHERE pb.player <> 'School Totals' AND (pb.player ILIKE %s OR pb.team ILIKE %s)
          AND c.conference IS NOT NULL AND c.conference <> 'Not D1'
          AND pb.gameid IN (SELECT gameid FROM display_games WHERE season = {season_at_cutoff} AND date <= {cutoff})
        GROUP BY pb.player, pb.team, c.conference
        -- Season points first, so the directory (and a broad search) leads with each team's real contributors.
        ORDER BY SUM(pb.pts) DESC NULLS LAST, gp DESC, pb.player LIMIT 80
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
        JOIN display_games g ON g.gameid = pb.gameid
        LEFT JOIN {_conference_source_sql('c')}
              ON c.season = g.season AND c.source_team = REPLACE(pb.team, '–', '-')
        WHERE pb.player = %s AND (%s = '' OR pb.team = %s)
          AND pb.gameid IN (SELECT gameid FROM display_games WHERE season = {season_at_cutoff} AND date <= {cutoff})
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
            JOIN display_games g ON g.gameid = pb.gameid
            JOIN {_conference_source_sql('c')}
              ON c.season = g.season AND c.source_team = REPLACE(pb.team, '–', '-')
            WHERE c.conference <> 'Not D1' AND pb.player <> 'School Totals'
              AND pb.gameid IN (SELECT gameid FROM display_games WHERE season = {season_at_cutoff} AND date <= {cutoff})
            GROUP BY pb.player, pb.team, c.conference HAVING COUNT(*) >= 3
        ), ranked AS (SELECT player, team, fg_pct, fg3_pct, {rank_columns} FROM averages)
        SELECT * FROM ranked WHERE player = %s AND team = %s
    """, (summary["player"], summary["team"]), one=True)
    ranks = {stat: {scope: rank_row[f"{stat}_{scope}"] for scope in ("team", "conference", "national")}
             for stat in rank_stats if stat not in ("fg_pct", "fg3_pct") or rank_row[stat] is not None} if rank_row else {}
    games = _query(f"""
        SELECT gameid, date, team, opponent, result, role, mp, pts, trb, ast, stl, blk, fgm, fga, fg3m, fg3a, ftm, fta
        FROM players_box WHERE player = %s AND team = %s
          AND gameid IN (SELECT gameid FROM display_games WHERE season = {season_at_cutoff} AND date <= {cutoff})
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
                WHERE season = %s AND poll_date::date <= %s
                GROUP BY poll_id, poll_date, season ORDER BY poll_date::date DESC, poll_id DESC LIMIT 1
            """, (get_season(as_of or arizona_today()), as_of or arizona_today()), one=True)
        if selected_poll is None:
            return jsonify({"source": source, "through_date": None, "selected_poll": None, "polls": [], "rows": []})
        rows = _query(f"""
            SELECT a.rank, a.team, c.conference, a.points,
                   a.poll_date AS through_date,
                   {_logo_sql('a.team')} AS logo_url
            FROM ap_polls a
            LEFT JOIN {_conference_source_sql('c')}
              ON c.season = a.season AND c.source_team = REPLACE(a.team, '–', '-')
            WHERE a.poll_id = %s ORDER BY a.rank
        """, (selected_poll["poll_id"],))
        rows = _attach_standings_records(rows, selected_poll['season'])
        polls = _query("""
            SELECT poll_id, poll_date, season
            FROM ap_polls
            GROUP BY poll_id, poll_date, season
            ORDER BY poll_date::date DESC, poll_id DESC
        """)
        return jsonify({"source": source, "through_date": selected_poll["poll_date"],
                        "selected_poll": selected_poll, "polls": polls, "rows": rows,
                        "records_through_date": min(as_of or arizona_today(), arizona_today()).isoformat()})
    elif source == "kenpom":
        rows = _query(f"""
            SELECT kenpom_rank AS rank, team, conference, record, net_rating, off_rating, def_rating, tempo,
                   ranking_date AS through_date,
                   {_logo_sql('k.team')} AS logo_url
            FROM kenpom_rankings k
            WHERE ranking_date = (SELECT MAX(ranking_date) FROM kenpom_rankings
                                  WHERE ranking_date <= COALESCE(%s::date, (SELECT MAX(date) FROM display_games)))
            ORDER BY kenpom_rank
        """, (as_of,))
        rows = _canonicalize_rankings(rows, source="kenpom", site_conferences=True)
    elif source == "trank":
        if not _query("SELECT to_regclass('torvik_ratings') AS ready", one=True)["ready"]:
            return jsonify({"source": source, "through_date": None, "rows": []})
        rows = _query(f"""
            SELECT t.trank AS rank, t.team, COALESCE(c.conference, t.conference) AS conference, t.record,
                   t.adj_oe AS off_rating, t.adj_oe_rank AS off_rating_rank, t.adj_de AS def_rating,
                   t.adj_de_rank AS def_rating_rank, t.adj_tempo AS tempo, t.barthag, t.wab, t.wab_rank,
                   t.adj_oe - t.adj_de AS net_rating, t.ranking_date AS through_date,
                   {_logo_sql('t.team')} AS logo_url
            FROM torvik_ratings t
            LEFT JOIN conferences c ON c.season = t.season AND c.team = t.team
            WHERE t.ranking_date = (SELECT MAX(ranking_date) FROM torvik_ratings
                                    WHERE ranking_date <= COALESCE(%s::date, (SELECT MAX(date) FROM display_games)))
            ORDER BY t.trank
        """, (as_of,))
    elif source == "net":
        rows = _query(f"""
            SELECT net_rank AS rank, team, conference, wins, losses,
                   quad1_wins, quad1_losses, quad2_wins, quad2_losses,
                   source_through_date AS through_date,
                   {_logo_sql('n.team')} AS logo_url
            FROM net_rankings n
            WHERE ranking_date = (SELECT MAX(ranking_date) FROM net_rankings
                                  WHERE season = %s
                                    AND ranking_date <= COALESCE(%s::date, (SELECT MAX(date) FROM display_games)))
            ORDER BY net_rank
        """, (get_season(as_of or arizona_today()), as_of))
        rows = _canonicalize_rankings(rows, site_conferences=True)
        if not rows:
            # The NCAA first publishes the NET in early December; last season's final list is not this season's.
            return jsonify({"source": source, "through_date": None, "rows": [], "pending": True})
    else:
        return jsonify({"error": "source must be net, kenpom, trank, or ap"}), 400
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
            JOIN display_games g ON g.gameid = pb.gameid
            LEFT JOIN {_conference_source_sql('c')}
              ON c.season = g.season AND c.source_team = REPLACE(pb.team, '–', '-')
            WHERE pb.player <> 'School Totals' AND (%s = '' OR c.conference = %s)
              AND c.conference IS NOT NULL AND c.conference <> 'Not D1'
              AND pb.date <= {cutoff} AND g.season = {_season_at_cutoff_sql()}
            GROUP BY pb.player, pb.team, c.conference HAVING COUNT(*) >= 3
            ORDER BY value DESC NULLS LAST, games DESC LIMIT 25
        """, (conference, conference))
    else:
        rows = _query(f"""
            SELECT m.team AS name, c.conference, COUNT(*) AS games,
                   ROUND(AVG(m.{stat})::numeric, 1) AS value,
                   {_logo_sql('m.team')} AS image_url
            FROM matchups m LEFT JOIN {_conference_source_sql('c')}
              ON c.season = m.season AND c.source_team = REPLACE(m.team, '–', '-')
            WHERE (%s = '' OR c.conference = %s)
              AND c.conference IS NOT NULL AND c.conference <> 'Not D1'
              AND m.date <= {cutoff} AND m.season = {_season_at_cutoff_sql()}
            GROUP BY m.team, c.conference HAVING COUNT(*) >= 3
            ORDER BY value DESC NULLS LAST, games DESC LIMIT 25
        """, (conference, conference))
    return jsonify({"scope": scope, "stat": stat, "label": LEADER_STATS[stat], "rows": rows})


@app.get("/api/conferences")
def platform_conferences():
    return jsonify(_query(f"SELECT DISTINCT conference FROM conferences WHERE season = {_conference_season_sql()} AND conference IS NOT NULL AND conference <> 'Not D1' ORDER BY conference"))


def _season_standings(season=None, cutoff=None):
    """Use canonical scores plus deduplicated ESPN finals until boxes arrive."""
    from utility.standings import build_standings
    cutoff = cutoff or min(_as_of_arg() or arizona_today(), arizona_today())
    season = season or get_season(cutoff)
    directory = _query(f"""
        SELECT c.team, c.conference, {_logo_sql('c.team')} AS logo_url,
               {_ap_rank_sql('c.team', "DATE '" + cutoff.isoformat() + "'")} AS ap_rank
        FROM conferences c WHERE c.season = %s AND c.conference <> 'Not D1'
    """, (season,))
    games = _query("""SELECT gameid, date, season, away_team, home_team, away_points, home_points
        FROM display_games WHERE season = %s AND date <= %s""", (season, cutoff))
    table = _query("SELECT to_regclass('game_broadcasts') AS broadcasts", one=True)
    finals = []
    if table and table['broadcasts']:
        finals = _query("""SELECT source_event_id AS gameid, game_date AS date, season,
            away_team, home_team, (to_jsonb(b)->>'away_points')::integer AS away_points,
            (to_jsonb(b)->>'home_points')::integer AS home_points,
            'espn' AS score_source, 'final' AS score_status
            FROM display_broadcasts b WHERE season = %s AND game_date <= %s
              AND (to_jsonb(b)->>'is_final')::boolean IS TRUE""", (season, cutoff))
    aliases = _query("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type='team'")
    return build_standings(directory, games, finals, aliases, season, cutoff)


def _attach_standings_records(rows, season=None, cutoff=None):
    from utility.standings import team_resolver
    standings = _season_standings(season, cutoff)
    aliases = _query("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type='team'")
    resolve = team_resolver(standings, aliases)
    records = {row['team']: row for row in standings}
    for row in rows:
        row['team'] = resolve(row['team'])
        record = records.get(row['team'])
        row['wins'] = record['wins'] if record else 0
        row['losses'] = record['losses'] if record else 0
        if record:
            row['conference'] = record['conference']
            row['logo_url'] = record['logo_url'] or row.get('logo_url')
    return rows


@app.get("/api/conferences/<path:name>/standings")
def platform_conference_standings(name):
    rows = [row for row in _season_standings() if row['conference'] == name]
    return jsonify({"conference": name, "rows": rows})


def _watch_lists_ready():
    tables = _query("""SELECT to_regclass('watch_lists') AS lists,
                              to_regclass('watch_list_items') AS items""", one=True)
    return bool(tables and tables["lists"] and tables["items"])


@app.get("/api/watchlists")
def watchlists():
    if not _watch_lists_ready():
        return jsonify({"error": "Watchlists are not installed yet"}), 503
    rows = _query("""SELECT l.id, l.name, l.created_at, COUNT(i.id) AS item_count,
                    COALESCE(jsonb_agg(jsonb_build_object('gameid', i.gameid, 'date', i.game_date,
                        'away_team', i.away_team, 'home_team', i.home_team)) FILTER (WHERE i.id IS NOT NULL), '[]'::jsonb) AS games
                    FROM watch_lists l LEFT JOIN watch_list_items i ON i.watch_list_id=l.id
                    AND NOT EXISTS (SELECT 1 FROM schedule_exclusions x WHERE x.active
                        AND x.game_date=i.game_date AND (x.gameid=i.gameid OR
                        schedule_pair_key(x.away_team,x.home_team)=schedule_pair_key(i.away_team,i.home_team)))
                    GROUP BY l.id ORDER BY l.created_at, l.id""")
    return jsonify({"lists": rows})


@app.post("/api/watchlists")
def create_watchlist():
    if not _watch_lists_ready():
        return jsonify({"error": "Watchlists are not installed yet"}), 503
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("name", "")).strip()
    if not name or len(name) > 80:
        return jsonify({"error": "List name must be between 1 and 80 characters"}), 400
    row = _query("""INSERT INTO watch_lists (name) VALUES (%s)
                   ON CONFLICT DO NOTHING
                   RETURNING id, name, created_at""", (name,), one=True)
    if not row:
        return jsonify({"error": "A watchlist with that name already exists"}), 409
    commit_query_connection()
    return jsonify({"list": {**row, "item_count": 0}}), 201


@app.route("/api/watchlists/<int:list_id>", methods=["PATCH", "DELETE"])
def manage_watchlist(list_id):
    if not _watch_lists_ready():
        return jsonify(error="Watchlists are not installed yet"), 503
    if request.method == "DELETE":
        row = _query("DELETE FROM watch_lists WHERE id=%s RETURNING id", (list_id,), one=True)
    else:
        payload = request.get_json(silent=True)
        name = payload.get("name") if isinstance(payload, dict) else None
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            return jsonify(error="List name must be between 1 and 80 characters"), 400
        try:
            row = _query("UPDATE watch_lists SET name=%s WHERE id=%s RETURNING id, name",
                         (name.strip(), list_id), one=True)
        except (psycopg2.errors.UniqueViolation, sqlite3.IntegrityError):
            return jsonify(error="A watchlist with that name already exists"), 409
    if not row:
        return jsonify(error="Watchlist not found"), 404
    commit_query_connection()
    return jsonify({"list": row})


@app.get("/api/watchlists/<int:list_id>")
def watchlist_detail(list_id):
    if not _watch_lists_ready():
        return jsonify({"error": "Watchlists are not installed yet"}), 503
    listing = _query("SELECT id, name, created_at FROM watch_lists WHERE id=%s", (list_id,), one=True)
    if not listing:
        return jsonify({"error": "Watchlist not found"}), 404
    items = _query(f"""SELECT i.id, i.season, i.game_date, i.game_date AS date,
                     COALESCE(g.gameid, i.gameid) AS gameid, i.gameid AS saved_gameid,
                     i.away_team, i.home_team, i.added_at, g.away_points, g.home_points,
                     {_logo_sql('i.away_team')} AS away_logo,
                     {_logo_sql('i.home_team')} AS home_logo,
                     {_ap_rank_sql('i.away_team', 'i.game_date')} AS away_rank,
                     {_ap_rank_sql('i.home_team', 'i.game_date')} AS home_rank
                     FROM watch_list_items i LEFT JOIN display_games g ON g.gameid=(
                         SELECT candidate.gameid FROM display_games candidate
                         WHERE candidate.date=i.game_date AND (candidate.gameid=i.gameid OR
                             ({_canonical_team_sql('candidate.away_team')}={_canonical_team_sql('i.away_team')}
                              AND {_canonical_team_sql('candidate.home_team')}={_canonical_team_sql('i.home_team')}))
                         ORDER BY candidate.gameid LIMIT 1
                     ) AND g.date=i.game_date WHERE i.watch_list_id=%s
                     AND NOT EXISTS (SELECT 1 FROM schedule_exclusions x WHERE x.active
                        AND x.game_date=i.game_date AND (x.gameid=i.gameid OR
                        schedule_pair_key(x.away_team,x.home_team)=schedule_pair_key(i.away_team,i.home_team)))
                     ORDER BY i.game_date, i.added_at, i.id""", (list_id,))
    _attach_watch_options(items)
    ranks_by_date = {}
    aliases = _query("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type='team'")
    names = {row['source_name']: row['canonical_name'] for row in aliases}
    for item in items:
        cutoff = min(date.fromisoformat(item['date']), _as_of_arg() or arizona_today())
        if cutoff not in ranks_by_date:
            ranks_by_date[cutoff] = {row['team']: row['kenpom_rank'] for row in _watch_kenpom(cutoff)}
        for side in ('away', 'home'):
            team = item[f'{side}_team']
            item[f'{side}_kenpom_rank'] = ranks_by_date[cutoff].get(team, ranks_by_date[cutoff].get(names.get(team)))
    return jsonify({"list": listing, "items": items})


@app.post("/api/watchlists/<int:list_id>/items")
def add_watchlist_item(list_id):
    if not _watch_lists_ready():
        return jsonify({"error": "Watchlists are not installed yet"}), 503
    payload = request.get_json(silent=True) or {}
    required = ("season", "date", "gameid", "away_team", "home_team")
    if any(not str(payload.get(key, "")).strip() for key in required):
        return jsonify({"error": "season, date, gameid, away_team, and home_team are required"}), 400
    excluded = _query('''SELECT 1 FROM schedule_exclusions WHERE active AND game_date::text=%s
        AND (gameid=%s OR schedule_pair_key(away_team,home_team)=schedule_pair_key(%s,%s)) LIMIT 1''',
        (str(payload['date'])[:10], str(payload['gameid']), str(payload['away_team']), str(payload['home_team'])), one=True)
    if excluded:
        return jsonify({'error': 'This game is no longer on the regular-season schedule'}), 409
    duplicate = _query("""SELECT id FROM watch_list_items WHERE watch_list_id=%s
                          AND game_date::text=%s AND (gameid=%s OR (away_team=%s AND home_team=%s)) LIMIT 1""",
                       (list_id, str(payload['date'])[:10], str(payload['gameid']).strip(),
                        str(payload['away_team']).strip(), str(payload['home_team']).strip()), one=True)
    if duplicate:
        return jsonify({"error": "This game is already in this watchlist"}), 409
    try:
        row = _query("""INSERT INTO watch_list_items
            (watch_list_id, season, game_date, gameid, away_team, home_team)
            SELECT %s, %s, %s::date, %s, %s, %s
            WHERE EXISTS (SELECT 1 FROM watch_lists WHERE id=%s)
            ON CONFLICT (watch_list_id, game_date, gameid) DO NOTHING
            RETURNING id, season, game_date, gameid, away_team, home_team, added_at""",
            (list_id, str(payload["season"]).strip(), str(payload["date"])[:10],
             str(payload["gameid"]).strip(), str(payload["away_team"]).strip(),
             str(payload["home_team"]).strip(), list_id), one=True)
    except (psycopg2.errors.InvalidDatetimeFormat, psycopg2.errors.CheckViolation, sqlite3.IntegrityError):
        return jsonify({"error": "Invalid game date or team data"}), 400
    if not row:
        if not _query("SELECT 1 FROM watch_lists WHERE id=%s", (list_id,), one=True):
            return jsonify({"error": "Watchlist not found"}), 404
        row = _query("""SELECT id, season, game_date, gameid, away_team, home_team, added_at
                        FROM watch_list_items WHERE watch_list_id=%s AND game_date=%s::date AND gameid=%s""",
                     (list_id, str(payload["date"])[:10], str(payload["gameid"]).strip()), one=True)
    commit_query_connection()
    return jsonify({"item": row}), 201


@app.delete("/api/watchlists/<int:list_id>/items")
def remove_watchlist_item(list_id):
    if not _watch_lists_ready():
        return jsonify({"error": "Watchlists are not installed yet"}), 503
    payload = request.get_json(silent=True) or {}
    if not payload.get("gameid") or not payload.get("date"):
        return jsonify({"error": "gameid and date are required"}), 400
    _query("DELETE FROM watch_list_items WHERE watch_list_id=%s AND gameid=%s AND game_date=%s::date",
           (list_id, str(payload["gameid"]), str(payload["date"])[:10]))
    commit_query_connection()
    return jsonify({"ok": True})


def _attach_watch_options(games):
    """Batch enrich panels; stay compatible until the additive migration runs."""
    from utility.game_broadcasts import attach_broadcasts
    if not games:
        return games
    table = _query("SELECT to_regclass('game_broadcasts') AS broadcasts", one=True)
    listings, aliases = [], []
    if table and table["broadcasts"]:
        dates = sorted({str(game["date"])[:10] for game in games})
        listings = _query("SELECT * FROM display_broadcasts WHERE game_date=ANY(%s::date[])", (dates,))
        if listings:
            aliases = _query("SELECT source_name,canonical_name FROM name_mappings WHERE mapping_type='team'")
    return attach_broadcasts(games, listings, aliases,
                             score_cutoff=min(_as_of_arg() or arizona_today(), arizona_today()))


def _dedupe_schedule(games):
    """Drop the stale copy of a game the schedule holds with home and away swapped."""
    from utility.game_broadcasts import dedupe_fixtures
    if len(games) < 2:
        return games
    dates = sorted({str(game["date"])[:10] for game in games})
    table = _query("SELECT to_regclass('game_broadcasts') AS broadcasts", one=True)
    listings = (_query("""SELECT game_date, away_team, home_team FROM display_broadcasts
                          WHERE source='espn' AND game_date=ANY(%s::date[])""", (dates,))
                if table and table["broadcasts"] else [])
    aliases = _query("SELECT source_name,canonical_name FROM name_mappings WHERE mapping_type='team'")
    return dedupe_fixtures(games, listings, aliases)


def _espn_latest_results():
    table = _query("SELECT to_regclass('game_broadcasts') AS broadcasts", one=True)
    if not table or not table["broadcasts"]:
        return []
    # JSON lookup also works before the score columns have been migrated.
    return _query("""SELECT season,MAX(game_date) AS latest_result_date FROM display_broadcasts b
        WHERE (to_jsonb(b)->>'is_final')::boolean IS TRUE AND game_date<=%s GROUP BY season""",
        (arizona_today(),))


def _watch_kenpom(cutoff):
    season = get_season(cutoff)
    rows = _query("""
        SELECT * FROM kenpom_rankings
        WHERE season=%s AND ranking_date=(SELECT MAX(ranking_date) FROM kenpom_rankings
            WHERE season=%s AND ranking_date<=%s)
        ORDER BY kenpom_rank
    """, (season, season, cutoff))
    return _canonicalize_rankings(rows, source="kenpom")


_march_lab_snapshots = SnapshotCache()


@app.get("/api/march-lab")
def march_lab():
    cutoff = min(_as_of_arg() or arizona_today(), arizona_today())
    try:
        film_exclude = json.loads(request.args.get("film_exclude", "[]"))
    except (ValueError, TypeError):
        return jsonify(error="film_exclude must be a JSON array of notebook game IDs"), 400
    if not isinstance(film_exclude, list) or any(not isinstance(item, str) for item in film_exclude):
        return jsonify(error="film_exclude must be a JSON array of notebook game IDs"), 400
    film_search = request.args.get("film_search", "")[:200].strip()
    film_team = request.args.get("film_team", "")[:200].strip()
    key = (str(cutoff), request.args.get("espn_revision", ""), request.args.get("refresh", ""), film_search, film_team, tuple(sorted(set(film_exclude))))
    def build():
        payload = _march_lab_payload(cutoff, film_search, film_team, film_exclude)
        return gzip.compress(app.json.dumps(payload).encode("utf-8"), compresslevel=3)
    packed = _march_lab_snapshots.get_or_build(key, build)
    compressed = request.accept_encodings["gzip"] > 0
    response = Response(packed if compressed else gzip.decompress(packed), mimetype="application/json")
    response.vary.add("Accept-Encoding")
    if compressed:
        response.headers["Content-Encoding"] = "gzip"
    return response


def _march_lab_payload(cutoff, film_search="", film_team="", film_exclude=()):
    from utility.march_lab import build_march_lab
    season = get_season(cutoff)
    standings = _season_standings(season, cutoff)
    games = _query("""SELECT gameid, date, season, away_team, home_team, away_points, home_points
        FROM display_games WHERE season=%s AND date<=%s ORDER BY date, gameid""", (season, cutoff))
    tables = _query("SELECT to_regclass('game_broadcasts') AS broadcasts", one=True)
    finals = []
    if tables and tables['broadcasts']:
        finals = _query("""SELECT source_event_id AS gameid, game_date AS date, season,
            away_team, home_team, (to_jsonb(b)->>'away_points')::integer AS away_points,
            (to_jsonb(b)->>'home_points')::integer AS home_points,
            (to_jsonb(b)->>'is_final')::boolean AS is_final,
            (to_jsonb(b)->>'neutral_site')::boolean AS neutral_site
            FROM display_broadcasts b WHERE season=%s AND game_date<=%s
              AND (to_jsonb(b)->>'is_final')::boolean IS TRUE""", (season, cutoff))
        # Carry venue evidence onto the canonical final without replacing its score.
        from utility.game_broadcasts import alias_index, pair_matches
        aliases = _query("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type='team'")
        index = alias_index(aliases)
        by_date = {}
        for row in finals:
            by_date.setdefault(str(row['date'])[:10], []).append(row)
        for game in games:
            matches = [r for r in by_date.get(str(game['date'])[:10], [])
                       if pair_matches(game['away_team'], game['home_team'], r['away_team'], r['home_team'], index)]
            if len(matches) == 1:
                game['neutral_site'] = matches[0].get('neutral_site')
    else:
        aliases = _query("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type='team'")
    stats = ', '.join(f'm.{side}_{stat}' for side in ('team', 'opponent')
                      for stat in ('fgm', 'fg3m', 'fga', 'fta', 'ftm', 'tov', 'orb', 'drb', 'fg3a', 'ast', 'stl', 'blk', 'poss', 'pts'))
    boxes = _query(f"""SELECT m.gameid, m.season, m.date, m.team, m.opponent, {stats}
        FROM matchups m WHERE m.season=%s AND m.date<=%s
          AND EXISTS (SELECT 1 FROM display_games g WHERE g.gameid=m.gameid)""", (season, cutoff))
    kp = _watch_kenpom(cutoff)
    search_only = bool(film_search or film_team)
    ap = [] if search_only else _query("""SELECT team, rank, season, poll_date FROM ap_polls
        WHERE poll_id=(SELECT poll_id FROM ap_polls WHERE season=%s AND poll_date::date<=%s
            ORDER BY poll_date::date DESC, poll_id DESC LIMIT 1)""", (season, cutoff))
    upcoming = [] if search_only else _query("""SELECT gameid, date, season, team AS away_team, opponent AS home_team
        FROM display_schedule WHERE season=%s AND date>%s AND location='away' ORDER BY date, gameid""", (season, cutoff))
    upcoming = _dedupe_schedule(upcoming)
    _attach_watch_options(games + finals)
    return build_march_lab(standings, games, finals, boxes, kp, ap, upcoming, aliases, season, cutoff,
        film_search=film_search, film_team=film_team, film_exclude=film_exclude, search_only=search_only)


@app.get("/api/market/title-odds")
def market_title_odds():
    """National title chances from Kalshi and the sportsbooks (The Odds API), latest snapshot on or before the date."""
    from utility.market_lines import title_board
    cutoff = min(_as_of_arg() or arizona_today(), arizona_today())
    season = get_season(cutoff)
    if not _query("SELECT to_regclass('market_futures') AS ready", one=True)["ready"]:
        return jsonify({"season": season, "as_of": cutoff.isoformat(), "rows": [], "sources": {}})
    rows = _query(f"""SELECT f.*, {_logo_sql('f.team')} AS logo_url FROM market_futures f
        WHERE f.market='title' AND f.season=%s AND f.captured_on <= %s AND f.captured_on >= %s""",
        (season, cutoff, cutoff - timedelta(days=21)))
    return jsonify(_normalize({"season": season, "as_of": cutoff.isoformat(), **title_board(rows, cutoff)}))


@app.get("/api/bracket/watchlist")
def bracket_watchlist():
    from utility.field_watchlist import build_watchlist
    cutoff = _as_of_arg() or date.today()
    season = get_season(cutoff)
    net_rows = _query(f"""
        SELECT n.*, {_logo_sql('n.team')} AS logo_url FROM net_rankings n
        WHERE n.season=%s AND ranking_date=(SELECT MAX(ranking_date)
            FROM net_rankings WHERE season=%s AND source_through_date<=%s AND ranking_date<=%s)
        ORDER BY net_rank
    """, (season, season, cutoff, cutoff))
    net_rows = _canonicalize_rankings(net_rows)
    ranking_source = "NET"
    rows = net_rows
    fallback_builder = globals().get("_fallback_bracket_rankings")
    if fallback_builder:
        rows = fallback_builder(season, cutoff, net_rows) or net_rows
        ranking_source = "composite" if rows is not net_rows else "NET"
    kp = _watch_kenpom(cutoff)
    winners = _canonicalize_rankings(_query("""SELECT conference, team FROM conference_tournament_winners
        WHERE season=%s AND tournament_date<=%s""", (int(season[:4])+1, cutoff)))
    available_kp = _query("""SELECT season, MAX(ranking_date) AS ranking_date
        FROM kenpom_rankings WHERE ranking_date<=%s
        GROUP BY season ORDER BY season DESC LIMIT 1""", (arizona_today(),), one=True)
    result = build_watchlist(rows, kp, {r['conference']: r['team'] for r in winners}, season)
    return jsonify({**result, "as_of": cutoff.isoformat(), "season": season,
                    "ranking_source": ranking_source,
                    "net_date": net_rows[0]['source_through_date'] if net_rows else None,
                    "ranking_date": rows[0].get('through_date') if rows else None,
                    "kenpom_date": kp[0]['ranking_date'] if kp else None,
                    "has_net": bool(net_rows),
                    "available_kenpom": available_kp})


@app.get("/api/bracket/projection")
def bracket_projection():
    payload = _tournament_payload()
    return jsonify(payload["projection"] or {"available": False, "message": payload["projection_message"], "season": payload["season"]})


@app.get("/api/bracket/tournament")
def bracket_tournament():
    return jsonify(_tournament_payload())


def _fallback_bracket_rankings(season, cutoff, net_rows=()):
    """Rank every team for selection: KenPom and AP lead; the NET joins once published."""
    from utility.bracket_rankings import build_composite_rankings

    teams = _query(f"""
        SELECT c.team, c.conference, {_logo_sql('c.team')} AS logo_url
        FROM conferences c
        WHERE c.season=%s AND c.conference <> 'Not D1'
    """, (season,))
    teams = _canonicalize_rankings(teams)
    kenpom = _watch_kenpom(cutoff)
    ap = _query("""
        SELECT team, rank, poll_date AS through_date
        FROM ap_polls
        WHERE poll_id=(SELECT poll_id FROM ap_polls
                       WHERE season=%s AND poll_date::date<=%s
                       ORDER BY poll_date::date DESC, poll_id DESC LIMIT 1)
        ORDER BY rank
    """, (season, cutoff))
    ap = _canonicalize_rankings(ap, source="ap")
    standings = _query("""
        SELECT team, SUM(wins) AS wins, SUM(losses) AS losses
        FROM (
            SELECT away_team AS team,
                   CASE WHEN away_points > home_points THEN 1 ELSE 0 END AS wins,
                   CASE WHEN away_points < home_points THEN 1 ELSE 0 END AS losses
            FROM display_games
            WHERE season=%s AND date<=%s AND away_points IS NOT NULL AND home_points IS NOT NULL
            UNION ALL
            SELECT home_team AS team,
                   CASE WHEN home_points > away_points THEN 1 ELSE 0 END AS wins,
                   CASE WHEN home_points < away_points THEN 1 ELSE 0 END AS losses
            FROM display_games
            WHERE season=%s AND date<=%s AND away_points IS NOT NULL AND home_points IS NOT NULL
        ) records
        GROUP BY team
    """, (season, cutoff, season, cutoff))
    sos = _query("""
        SELECT m.team, AVG(r.adjpythagorean) AS sos
        FROM matchups_w_conferences m
        JOIN team_ratings r ON r.season=m.season AND r.team=m.opponent
        WHERE m.season=%s AND m.date<=%s
          AND r.ranking_date=(SELECT MAX(ranking_date) FROM team_ratings
                              WHERE season=%s AND ranking_date<=%s)
        GROUP BY m.team
    """, (season, cutoff, season, cutoff))
    return build_composite_rankings(teams, kenpom, ap, standings, sos, cutoff.isoformat(), net=net_rows or ())


def _bracketing_context(inputs):
    """Count canonical meetings once. Only actual results break ties."""
    meetings, results = {}, {}
    for a, b, home_win in inputs["played"]:
        pair = frozenset((a, b))
        winner = a if home_win else b
        wins = results.setdefault(pair, {})
        wins[winner] = wins.get(winner, 0) + 1
        meetings[pair] = meetings.get(pair, 0) + 1
    for a, b in inputs["remaining"]:
        pair = frozenset((a, b))
        meetings[pair] = meetings.get(pair, 0) + 1
    return {"meetings": meetings, "played": set(meetings), "results": results}


def _program_history(season):
    """Each team's school and coach NCAA tournament record before `season`, from coach_seasons."""
    from scraper.roster_scraper import team_resolver
    from utility.program_history import end_year_of, team_history
    tables = _query("SELECT to_regclass('coach_seasons') AS coach_seasons", one=True)
    if not tables["coach_seasons"]:
        return {}
    records = _query("""SELECT season, school_slug, school, coach_slug, coach, since, games, ncaa_result, ncaa_wins,
        career_ncaa, career_sweet_16, career_final_four, career_titles FROM coach_seasons""")
    with closing(get_db_connection()) as connection:
        resolve = team_resolver(connection, season)
    return team_history(records, end_year_of(season), resolve)


def _preseason_ap_votes(season, cutoff):
    """{site team: votes} in the season's first AP poll (top 25), the preseason term of the tournament model."""
    rows = _query("""SELECT a.team, a.points FROM ap_polls a
        WHERE a.poll_id = (SELECT poll_id FROM ap_polls WHERE season=%s AND poll_date<=%s ORDER BY poll_date::date, poll_id LIMIT 1)""", (season, cutoff))
    if not rows:
        return {}
    aliases = {row["source_name"]: row["canonical_name"] for row in
               _query("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type='team' AND source='ap'")}
    return {aliases.get(row["team"], row["team"].replace("–", "-")): float(row["points"] or 0) for row in rows}


def _season_inputs(season, cutoff, ranked, kenpom_by_team):
    """What the projected season and the field simulation start from: every team's rating, results through the
    cutoff, the games left, and each league's conference schedule length (last season's)."""
    from statistics import median
    start = int(season[:4]) - 1
    previous = f"{start}-{str(start + 1)[2:]}"
    played = _query("""SELECT date, home_team, away_team, home_points, away_points FROM games
        WHERE season=%s AND date<=%s AND home_points IS NOT NULL AND away_points IS NOT NULL""", (season, cutoff))
    from utility.timeline import captured_day, supplemental_finals
    live = cutoff == arizona_today()
    if live:
        played.extend(supplemental_finals(_query, season, cutoff, played))
        fixtures = _dedupe_schedule(_query("""SELECT date,team AS away_team,opponent AS home_team
            FROM display_schedule WHERE season=%s AND location='away' AND date>=%s ORDER BY date,gameid""", (season, cutoff)))
        remaining = [dict(date=g["date"], team=g["home_team"], opponent=g["away_team"]) for g in fixtures]
    else:
        # The mutable schedule has no publication timestamp. For a replay,
        # supplement dated finals only with fixtures captured by the lock.
        remaining = []
        if _query("SELECT to_regclass('model_prediction_archive') AS ready", one=True)["ready"]:
            fixtures = _query("""SELECT game_date AS date,home_team AS team,away_team AS opponent,captured_at
                FROM model_prediction_archive WHERE game_date>=%s AND game_date<%s ORDER BY game_date,gameid""",
                (cutoff, date(int(season[:4])+1, 10, 1)))
            remaining = [r for r in fixtures if r["captured_at"] and captured_day(r["captured_at"]) <= cutoff.isoformat()]
    league = _query("""SELECT c.conference, s.team, COUNT(*) AS games FROM schedule s
        JOIN conferences c ON c.team=s.team AND c.season=s.season
        JOIN conferences o ON o.team=s.opponent AND o.season=s.season AND o.conference=c.conference
        WHERE s.season=%s GROUP BY c.conference, s.team""", (previous,))
    # Last season's league games per team, less its conference tournament games (q teams play q - 1 games, two
    # teams each), under this season's league names.
    from utility.conference_tournaments import plan
    renamed = {"MAAC": "Metro", "WAC": "UAC"}
    counts = {}
    for row in league:
        counts.setdefault(renamed.get(row["conference"], row["conference"]), []).append(row["games"])
    per_conference = {}
    for conference, games in counts.items():
        bracket = plan(conference, len(games))
        per_conference[conference] = [g - 2 * (bracket["qualifiers"] - 1) / len(games) for g in games]
    teams = []
    for name, row in ranked.items():
        kenpom = kenpom_by_team.get(name) or {}
        teams.append({"team": name, "conference": row.get("conference"), "rating": kenpom.get("net_rating"), "tempo": kenpom.get("tempo")})
    # The schedule and results spell some schools differently from the rankings ("Louisiana–Monroe", "UC Irvine"):
    # a name the rankings use stands; otherwise dashes are normalized and the site's name mappings applied.
    aliases = {row["source_name"]: row["canonical_name"] for row in
               _query("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type='team'")}

    def canon(name):
        for candidate in (name, name.replace("–", "-")):
            if candidate in ranked:
                return candidate
        for candidate in (name, name.replace("–", "-")):
            if aliases.get(candidate) in ranked:
                return aliases[candidate]
        return name.replace("–", "-")

    # Some games are stored twice: once under each team's game id, sometimes a day apart (sources in different time
    # zones). Two teams never meet on consecutive days, so one game per pair within a day is kept, and a game already
    # played never counts again as still to play.
    from datetime import date as _date
    met = {}

    def unique(rows, home, away):
        out = []
        for row in rows:
            a, b = canon(row[home]), canon(row[away])
            day = row["date"] if isinstance(row["date"], _date) else _date.fromisoformat(str(row["date"])[:10])
            pair = frozenset((a, b))
            if any(abs((day - other).days) <= 1 for other in met.get(pair, ())):
                continue
            met.setdefault(pair, []).append(day)
            out.append((a, b, row))
        return out
    # Neutral floors from the broadcast listings (ESPN marks them), as (home, away) under the rankings' names.
    neutral = set()
    if _query("SELECT to_regclass('game_broadcasts') AS t", one=True)["t"]:
        for row in _query("""SELECT home_team, away_team FROM game_broadcasts b
                             WHERE season=%s AND (to_jsonb(b)->>'neutral_site')::boolean IS TRUE
                             AND game_date<=%s""", (season, cutoff)):
            neutral.add((canon(row["home_team"]), canon(row["away_team"])))
    # The latest published NET through the cutoff (none before December), under the rankings' names.
    net = {name: row["net_rank"] for name, row in ranked.items() if row.get("net_rank")}
    torvik = {}
    if _query("SELECT to_regclass('torvik_ratings') AS ready", one=True)["ready"]:
        torvik = {canon(r["team"]): r for r in _query("""SELECT team,trank,ranking_date FROM torvik_ratings
            WHERE season=%s AND ranking_date=(SELECT MAX(ranking_date) FROM torvik_ratings
            WHERE season=%s AND ranking_date<=%s)""", (season, season, cutoff))}
    for team in teams:
        name = team["team"]
        t = torvik.get(name, {})
        stamp = t.get("ranking_date")
        team.update(trank=t.get("trank"), trank_date=stamp, trank_age=(cutoff-_date.fromisoformat(stamp)).days if stamp else 0,
                    ap_rank=ranked[name].get("ap_rank"), kenpom_rank=ranked[name].get("kenpom_rank"))
    return {"teams": teams,
            "neutral": neutral,
            "net": net,
            "played": [(a, b, row["home_points"] > row["away_points"]) for a, b, row in unique(played, "home_team", "away_team")],
            "remaining": [(a, b) for a, b, row in unique(remaining, "team", "opponent")],
            "conference_games": {conf: round(median(counts)) for conf, counts in per_conference.items()}}


def _field_simulation(inputs, season, champions):
    """Every team's chance at an automatic bid, an at-large bid, the field and the round of 64 (utility.field_odds)."""
    from utility.bracket_projection import OPENING_GAMES, field_format
    from utility.field_odds import simulate_field
    from utility.tournament import load_calibration
    form = field_format(season)
    return simulate_field(**inputs, champions=champions,
                          selection=load_calibration().get("selection"),
                          field={"size": form["size"], "at_large_slots": form["at_large_slots"], "opening": OPENING_GAMES[form["size"]]})


def _conference_brackets(ranked, season_projection, field_sim, p_win):
    """Each conference tournament as the projected season plays it: seeded by projected standings, the likelier team
    winning every game. Its champions are the national bracket's automatic bids. Odds come from the simulation."""
    from utility.conference_tournaments import SOURCE
    logos = {name: row.get("logo_url") for name, row in ranked.items()}
    profiles = season_projection["teams"]
    out = []
    for conference, league in sorted(season_projection["conferences"].items()):
        bracket, rounds = league["plan"], league["rounds"]
        seed_of = {name: k + 1 for k, name in enumerate(league["standings"][:bracket["qualifiers"]])}
        games = []
        for number, round_ in enumerate(rounds, 1):
            for slot, game in enumerate(round_["games"]):
                teams = [{"team": name, "seed": seed, "logo_url": logos.get(name)} for seed, name in game["teams"]]
                home = (1 if teams[0]["seed"] < teams[1]["seed"] else -1) if game["campus"] else 0
                p = p_win(teams[0]["team"], teams[1]["team"], home)
                teams[0]["win_prob"], teams[1]["win_prob"] = round(p, 3), round(1 - p, 3)
                winner = next(t for t in teams if t["team"] == game["winner"])
                games.append({"id": f"{conference}-{number}-{slot}", "round": number, "round_name": round_["name"], "slot": slot,
                              "teams": teams, "winner": winner, "win_probability": winner["win_prob"],
                              "upset": winner["seed"] > min(t["seed"] for t in teams), "campus": game["campus"], "played": False, "gameid": None})
        kind = {"standard": "Byes for the top seeds", "stepladder": "Stepladder", "tiers": "Tiered byes"}[bracket["type"]]
        entries = [f"{piece} enter {name.lower()}" for r, name in enumerate(x["name"] for x in rounds) if r > 0 for piece in _seed_range(bracket, r)]
        standings = [{"team": name, "finish": k + 1, "seed": seed_of.get(name), "logo_url": logos.get(name),
                      "conference_record": profiles[name]["conference_record"], "record": profiles[name]["regular_season_record"]}
                     for k, name in enumerate(league["standings"])]
        out.append({"conference": conference, "members": len(league["standings"]), "qualifiers": bracket["qualifiers"], "format": kind,
                    "entries": entries, "site": bracket["site"], "reseeded": bracket["reseed"], "campus_rounds": bracket["campus_rounds"],
                    "note": ("2026 format no longer fits this league's size; a standard bracket is used" if bracket["fallback"] else bracket["note"]),
                    "champion": league["champion"], "champion_recorded": league["recorded"], "round_names": [x["name"] for x in rounds],
                    "games": games, "standings": standings,
                    "odds": sorted(({"team": name, "seed": seed_of.get(name), "logo_url": logos.get(name),
                                     "champion": round((field_sim.get(name) or {}).get("auto_bid", 0.0), 4)} for name in league["standings"]),
                                   key=lambda row: -row["champion"]),
                    "source": SOURCE})
    return out


def _seed_range(bracket, round_index):
    """Seeds that enter the bracket in a round, as "1-4" style text pieces."""
    from utility.conference_tournaments import _entrants
    seeds = _entrants(bracket, round_index)
    return [f"{seeds[0]}-{seeds[-1]}" if len(seeds) > 1 else str(seeds[0])] if seeds else []


def _forecast_inputs_stamp(season, cutoff):
    stamp = {}
    for table, column in (("net_rankings", "ranking_date"), ("torvik_ratings", "ranking_date"),
                          ("kenpom_rankings", "ranking_date"), ("ap_polls", "poll_date"),
                          ("games", "date"), ("game_broadcasts", "game_date"), ("schedule", "date"),
                          ("conference_tournament_winners", "tournament_date")):
        if not _query("SELECT to_regclass(%s) AS ready", (table,), one=True)["ready"]:
            continue
        year = int(season[:4])+1 if table == "conference_tournament_winners" else season
        where = "season=%s"
        params = [year]
        if table != "schedule":
            where += f" AND {column}<=%s"
            params.append(cutoff)
        if table == "game_broadcasts":
            where += " AND is_final AND source='espn'"
        stamp[table] = _query(f"SELECT MAX({column}) AS latest, COUNT(*) AS n FROM {table} WHERE {where}",
                              tuple(params), one=True)
    return stamp


def _tournament_payload():
    from utility.bracket_projection import build_projection, field_format
    from utility.tournament import MODEL_VERSION, _sigmoid, actual_as_of, load_calibration, preseason_margin, simulate_projection
    from modeling.form_projection import estimate_matchup
    from modeling.adjusted_efficiency import AdjustedEfficiencyModel, TOURNAMENT_SETTINGS
    from modeling.data import load_history

    as_of = min(_as_of_arg() or arizona_today(), arizona_today())
    season = get_season(as_of)
    tables = _query("SELECT to_regclass('tournament_brackets') AS tournament, to_regclass('bracket_net_snapshots') AS net, to_regclass('bracket_simulations') AS simulations", one=True)
    tournament = _query("SELECT * FROM tournament_brackets WHERE season = %s", (season,), one=True) if tables["tournament"] else None
    actual = None
    if tournament and tournament["announced_on"] <= as_of.isoformat():
        actual = actual_as_of(tournament["bracket_json"], as_of.isoformat())
    cutoff = min(as_of, date.fromisoformat(tournament["starts_on"]) - timedelta(days=1)) if tournament else as_of
    payload = {"season": season, "as_of": as_of.isoformat(), "actual": actual, "projection": None,
               "actual_message": "The tournament field is not available at this point in the selected season.",
               "projection_message": "No ranking data is available on or before this date in the selected season."}
    cached = _query("SELECT projection_json FROM bracket_simulations WHERE season=%s AND cutoff_date=%s AND model_version=%s",
                    (season, cutoff, MODEL_VERSION), one=True) if tables["simulations"] else None
    # The date alone cannot distinguish this morning's field from a new
    # publication or a final arriving later on the same day.
    freshness = None
    if cutoff == arizona_today():
        freshness = _forecast_inputs_stamp(season, cutoff)
        if cached and cached["projection_json"].get("input_stamp") != freshness:
            cached = None
    if cached:
        payload["projection"] = cached["projection_json"]
        payload["projection_message"] = None
        return payload
    archive = _query("SELECT * FROM bracket_net_snapshots WHERE season=%s AND snapshot_date<=%s ORDER BY snapshot_date DESC LIMIT 1",
                     (season, cutoff), one=True) if tables["net"] else None
    source_url = None
    if archive:
        rows = archive["rankings"]
        source_url = archive["source_url"]
    else:
        rows = _query(f"""
            SELECT DISTINCT ON (n.team) n.net_rank,n.team,n.conference,n.wins,n.losses,
                   n.source_through_date AS through_date, {_logo_sql('n.team')} AS logo_url
            FROM net_rankings n
            WHERE n.season=%s AND n.ranking_date=(SELECT MAX(ranking_date)
                FROM net_rankings WHERE season=%s AND source_through_date<=%s AND ranking_date<=%s)
            ORDER BY n.team,n.ranking_date DESC
        """, (season, season, cutoff, cutoff))
        rows = _canonicalize_rankings(rows)
    has_net = bool(rows)
    # KenPom and the AP poll order the field; a published NET refines it.
    blended = _fallback_bracket_rankings(season, cutoff, rows or ())
    ranking_source = "composite" if blended else "NET"
    rows = blended or rows
    if not rows:
        return payload
    # Canonical aliases can have duplicate stored NET rows after a rename.
    ranked = {}
    for row in sorted(rows, key=lambda row: row.get("selection_rank") or row.get("net_rank") or 9999):
        if row.get("conference") and row["conference"] != "Not D1":
            ranked.setdefault(row["team"], row)
    winners = _query("SELECT conference,team FROM conference_tournament_winners WHERE season=%s AND tournament_date<=%s",
                     (int(season[:4]) + 1, cutoff))
    try:
        kenpom_by_team = {row["team"]: row for row in _watch_kenpom(cutoff)}
        recorded = {row["conference"]: row["team"] for row in winners}
        season_inputs = _season_inputs(season, cutoff, ranked, kenpom_by_team)
        # The projected season: every remaining game, projected standings, conference tournaments in their own
        # formats, and each team's Selection Sunday profile. Its champions take the automatic bids and its profile
        # ranking orders the at-large pool and the seed list. With too few rated teams, today's rankings stand in.
        season_projection = None
        if sum(1 for team in season_inputs["teams"] if team["rating"] is not None) >= 0.8 * len(ranked):
            from utility.field_odds import project_season
            # Simulated seasons first: their conference title odds decide how many leagues the projection hands to a
            # team other than the No. 1 seed (top seeds win about a third of conference tournaments).
            field_sim = _field_simulation(season_inputs, season, recorded)
            season_projection = project_season(**season_inputs, champions=recorded, selection=load_calibration().get("selection"),
                                               seeding=load_calibration().get("seeding"),
                                               net_weights=(load_calibration().get("net_estimate") or {}).get("weights"),
                                               title_odds={name: odds["auto_bid"] for name, odds in field_sim.items()})
        if season_projection:
            profiles = season_projection["teams"]
            # The at-large model picks the field; the seed-list model (the committee's team sheet) orders it.
            field_rows = [{**row, "selection_rank": profiles[name]["selection_rank"], "seed_score": profiles[name]["seed_score"],
                           "selection_score": profiles[name]["selection_score"],
                           "ranking_basis": "projected season"} for name, row in ranked.items()]
            field_champions = {conf: league["champion"] for conf, league in season_projection["conferences"].items()}
        else:
            field_rows, field_champions = list(ranked.values()), recorded
        context = _bracketing_context(season_inputs)
        if season_projection:
            # Conference tournament games also count toward the earliest
            # permitted NCAA rematch. Keep projected results out of head-to-head.
            for league in season_projection["conferences"].values():
                if not league["recorded"]:
                    for stage in league["rounds"]:
                        for game in stage["games"]:
                            pair = frozenset(team for _, team in game["teams"])
                            context["meetings"][pair] = context["meetings"].get(pair, 0) + 1
                            context["played"].add(pair)
        field = build_projection(field_rows, field_champions, size=field_format(season)["size"], context=context)
        plan = None
        if season == "2026-27":
            from utility import tournament_sites
            plan = tournament_sites.assign(field, *tournament_sites.geography(_query, season, cutoff))
            field["placement"]["sites_assigned"] = bool(plan)
        recorded_teams = set(recorded.values())

        def relabel(node):
            # Champions the projection predicted, not ones already crowned.
            if isinstance(node, dict):
                if node.get("bid_source") == "recorded" and node.get("team") not in recorded_teams:
                    node["bid_source"] = "projected champion"
                for value in node.values():
                    relabel(value)
            elif isinstance(node, list):
                for value in node:
                    relabel(value)
        relabel(field)
        with closing(get_db_connection()) as connection:
            history = load_history(connection, cutoff, season, inclusive=True)
        adjusted_model = AdjustedEfficiencyModel(history, season, **TOURNAMENT_SETTINGS)
        rank_points = {row["team"]: 68.0 + max(0, len(ranked) + 1 - (row.get("selection_rank") or row.get("net_rank") or len(ranked))) * 0.08
                       for row in ranked.values()}
        used_rank_fallback = [False]

        def kenpom_margin(team, opponent):
            """KenPom's projected neutral-court margin (adjusted efficiency gap x pace), when both teams are rated."""
            a, b = kenpom_by_team.get(team), kenpom_by_team.get(opponent)
            if not a or not b or a.get("net_rating") is None or b.get("net_rating") is None:
                return None
            tempos = [row["tempo"] for row in (a, b) if row.get("tempo")]
            pace = sum(tempos) / len(tempos) if len(tempos) == 2 else 68.0
            return (a["net_rating"] - b["net_rating"]) * pace / 100

        def predict(team, opponent):
            kenpom = kenpom_margin(team, opponent)
            try:
                estimate = estimate_matchup(team, opponent, "neutral", history, model=adjusted_model)
                spread = math.hypot(adjusted_model._deviation(team), adjusted_model._deviation(opponent))
                return (estimate[team]["median_pts"], estimate[opponent]["median_pts"], spread,
                        min(estimate[team]["games_used"], estimate[opponent]["games_used"]), kenpom)
            except ValueError:
                # Early-season teams can lack the three games the adjusted model needs. KenPom carries the
                # estimate when it can; otherwise a transparent ranking-based estimate keeps the bracket usable.
                if kenpom is not None:
                    return 70 + kenpom / 2, 70 - kenpom / 2, None, 0, kenpom
                used_rank_fallback[0] = True
                return rank_points.get(team, 70.0), rank_points.get(opponent, 70.0), None, 0, None
        preseason_votes = _preseason_ap_votes(season, cutoff)
        preseason_weight = (load_calibration().get("preseason") or {}).get("points_per_sqrt_vote")
        uncertainty = {}
        if preseason_votes and preseason_weight:
            uncertainty["preseason_margin"] = lambda a, b: preseason_margin(preseason_votes.get(a, 0.0), preseason_votes.get(b, 0.0), preseason_weight)
        # Every team's chance to make the field, and where a team outside the projected field would likely land.
        if not season_projection:
            field_sim = _field_simulation(season_inputs, season, recorded)
        slope = load_calibration()["logistic_slope"]
        by_seed = {}
        for region in field["regions"]:
            for entry in region["games"]:
                for side in (entry["top"], entry["bottom"]):
                    if not side["play_in"]:
                        by_seed.setdefault(side["seed"], []).append(side["teams"][0]["team"])
        projected = {team for names in by_seed.values() for team in names} | {
            team["team"] for region in field["regions"] for entry in region["games"] for side in (entry["top"], entry["bottom"]) for team in side["teams"]}
        rating_of = lambda team: (kenpom_by_team.get(team) or {}).get("net_rating") or -10.0

        def outsider_win(team):
            def p_win(rival):
                margin = kenpom_margin(team, rival)
                if margin is None:
                    margin = (rating_of(team) - rating_of(rival)) * 0.68
                if uncertainty.get("preseason_margin"):
                    margin += uncertainty["preseason_margin"](team, rival)
                return _sigmoid(slope * margin)
            return p_win
        path_requests = {}
        for name, odds in field_sim.items():
            if name in projected or odds["round_of_64"] < 1e-4 or odds["expected_seed"] is None:
                continue
            line = min(16, max(1, round(odds["expected_seed"])))
            line = next(l for l in sorted(by_seed, key=lambda l: abs(l - line)) if by_seed[l])
            slot = min(by_seed[line], key=lambda team: abs(rating_of(team) - rating_of(name)))
            path_requests[name] = (slot, outsider_win(name))
        uncertainty["path_odds"] = path_requests
        result = simulate_projection(field, predict, uncertainty=uncertainty)
        if plan:
            tournament_sites.attach_games(result, plan)
        field_teams = {team["team"] for game in result["games"] for team in game["teams"]}
        result["preseason_ap_votes"] = {team: preseason_votes[team] for team in sorted(field_teams) if team in preseason_votes}
        # Every Division I team's chance to reach each round: its chance to reach the round of 64 (simulated season,
        # conference tournament, at-large selection, Opening Round) times its chance to advance from its likely slot,
        # scaled so each round's chances add up to the teams it holds.
        odds_by_team = {row["team"]: row for row in result["odds"]}
        keys = ("second_round", "sweet_16", "elite_8", "final_four", "title_game", "champion")
        totals = {"round_of_64": 64, "second_round": 32, "sweet_16": 16, "elite_8": 8, "final_four": 4, "title_game": 2, "champion": 1}
        rows = []
        for name, row in ranked.items():
            sim = field_sim.get(name) or {}
            odds = odds_by_team.get(name)
            if odds:
                start = odds["opening_round"] if odds.get("opening_round") is not None else 1.0
                conditional = {key: odds[key] / start if start else 0.0 for key in keys}
            else:
                path = result.get("path_odds", {}).get(name, {})
                conditional = {key: path.get(number, 0.0) for number, key in enumerate(keys, 1)}
            r64 = sim.get("round_of_64", 0.0)
            sheet = season_projection["teams"][name] if season_projection else {}
            rows.append({"team": name, "conference": row.get("conference"), "rank": sheet.get("selection_rank") or row.get("selection_rank") or row.get("net_rank"),
                         **{k: sheet.get(k) for k in ("kenpom_rank", "trank", "trank_date", "ap_rank", "projected_sos",
                                                      "q1_wins", "q12_wins", "sor_rank", "projected_tournament_wins", "seed_score")},
                         "logo_url": (odds or {}).get("logo_url") or row.get("logo_url"), "seed": (odds or {}).get("seed"), "in_field": odds is not None,
                         "make_field": sim.get("field", 0.0), "auto_bid": sim.get("auto_bid", 0.0), "at_large": sim.get("at_large", 0.0),
                         "opening_round": sim.get("opening_round", 0.0), "round_of_64": r64, **{key: r64 * conditional[key] for key in keys},
                         **({"projected_record": season_projection["teams"][name]["record"], "projected_wab": season_projection["teams"][name]["wab"],
                             "conference_finish": season_projection["teams"][name]["conference_finish"],
                             "projected_champion": season_projection["teams"][name]["conference_champion"],
                             "net_now": season_projection["teams"][name]["net_now"],
                             "net_now_estimated": season_projection["teams"][name]["net_now_estimated"],
                             "projected_net": season_projection["teams"][name]["projected_net"]}
                            if season_projection and name in season_projection["teams"] else {})})
        previous = None
        for key, total in totals.items():
            # Scale to the round's total. A team can never be likelier to reach a round than the one before it, so it
            # stops at its previous-round chance and the rest absorb the difference.
            cap = {id(r): (r[previous] if previous else 1.0) for r in rows}
            for r in rows:
                r[key] = min(r[key], cap[id(r)])
            for _ in range(50):
                free = [r for r in rows if r[key] < cap[id(r)] - 1e-12]
                need = total - sum(r[key] for r in rows if r not in free)
                have = sum(r[key] for r in free)
                if not free or have <= 0 or abs(need - have) < 1e-9:
                    break
                for r in free:
                    r[key] = min(cap[id(r)], r[key] * need / have)
            previous = key
        for r in rows:
            for key in totals:
                r[key] = round(r[key], 5)
        for r in rows:
            r["round_of_32"] = r.pop("second_round")
            for key in ("make_field", "auto_bid", "at_large", "opening_round"):
                r[key] = round(r[key], 5)
        result["team_odds"] = rows
        result.pop("path_odds", None)
        if season_projection:
            from utility.field_odds import GAME_SLOPE, HOME_COURT

            def conference_p_win(a, b, home):
                margin = kenpom_margin(a, b)
                if margin is None:
                    margin = (rating_of(a) - rating_of(b)) * 0.68
                return float(_sigmoid(GAME_SLOPE * (margin + home * HOME_COURT)))
            result["conference_tournaments"] = _conference_brackets(ranked, season_projection, field_sim, conference_p_win)
            result["season_projection_method"] = (
                "Expected wins use KenPom margins, pace and venue. Missing schedule slots are estimated. "
                "Conference tournaments add results and award automatic bids. The model combines projected NET, "
                "KenPom, T-Rank, AP and schedule strength with wins above bubble, strength of record and quadrant wins. "
                "These weights are estimates of committee behavior.")
            result["method"] = result["season_projection_method"]
            result["selection_inputs"] = {"results": len(season_inputs["played"]),
                "scheduled": len(season_inputs["remaining"]), "net_teams": len(season_inputs["net"]),
                "trank_date": next((t["trank_date"] for t in season_inputs["teams"] if t["trank_date"]), None)}
        # School history is shown for context; it is not part of the margin (it did not hold up out of sample).
        history_by_team = _program_history(season)
        result["program_history"] = {team: history_by_team[team] for team in sorted(field_teams) if team in history_by_team}
    except ValueError as error:
        payload["projection_message"] = str(error)
        return payload
    result.update(available=True, input_stamp=freshness, cutoff_date=cutoff.isoformat(), season=season, source_url=source_url,
                  ranking_source=ranking_source, has_net=has_net,
                  model_method="Pre-tournament opponent-adjusted model" if tournament else "Opponent-adjusted model",
                  model_version=MODEL_VERSION,
                  model_note=(("The field comes from a projected season: every remaining game at its expected result, projected conference "
                               "standings seeding each conference tournament in its own format, simulated odds informing the champion "
                               "(its champion takes the automatic bid), and the at-large pool and seed list ordered by each team's projected "
                               "Selection Sunday profile. The model uses KenPom, projected NET, T-Rank, AP and schedule strength alongside WAB, strength of record and quadrant wins. The weights are estimates. ")
                              if season_projection else
                              ("Teams are ordered by KenPom and the AP poll, which lead the blend; record and schedule strength only break ties. " +
                               ("The published NET and Quadrant results refine that order. " if has_net else "NET is not yet published, so it is not used. "))) +
                  ("Rank-based estimates fill sparse early-season teams until the adjusted model has enough games. " if used_rank_fallback[0] else "") +
                  "Each game's margin blends this site's opponent-adjusted model (ratings fitted jointly across the opponent network, with schedule strength and shrinkage for small samples) with KenPom's, trusting KenPom more until teams have played more games; both use only data through the cutoff, on neutral courts. A preseason AP poll term adds points for teams ranked before the season, and win probabilities are calibrated to every NCAA tournament game since 2008. The bracket is built around historical pillars: how many of each seed win each round in real tournaments since 2008 (the round of 32 through the champion). Within that shape the model's matchup probabilities decide who pulls off the upsets and who survives; the whole bracket is chosen at once, trading each pick's chance against distance from the pillars, and no seed goes further than history has seen. Replayed on 16 past tournaments it averaged 926 of 1,920 points and 8.8 first-round upsets a year (real: 8.9).")
    payload["projection"] = result
    payload["projection_message"] = None
    if tables["simulations"]:
        with closing(get_db_connection()) as connection:
            with connection.cursor() as cursor:
                cursor.execute("""INSERT INTO bracket_simulations (season,cutoff_date,model_version,projection_json)
                    VALUES (%s,%s,%s,%s::jsonb) ON CONFLICT (season,cutoff_date,model_version)
                    DO UPDATE SET projection_json=EXCLUDED.projection_json,updated_at=NOW()""",
                    (season,cutoff,MODEL_VERSION,json.dumps(_normalize(result))))
            connection.commit()
    return payload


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
    from modeling.data import load_history, load_net_rankings

    with closing(get_db_connection()) as connection:
        history = load_history(connection, target)
        net = load_net_rankings(connection, target)
        if history.empty:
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



from utility.espn_poller import start as start_espn_poller
from utility.repo_sync import start as start_repo_sync

try:
    from utility.model_evaluation import archive_ready
    with closing(get_db_connection()) as archive_connection:
        MODEL_ARCHIVE_READY = archive_ready(archive_connection)
except Exception:
    MODEL_ARCHIVE_READY = False
    app.logger.exception('Model evaluation archive is unavailable')

try:
    from utility import assessment_jobs
    with closing(get_db_connection()) as assessment_connection:
        assessment_jobs.install(assessment_connection)
    ASSESSMENTS_READY = True
except Exception:
    ASSESSMENTS_READY = False
    app.logger.exception('Postgame assessment jobs are unavailable')

start_espn_poller()
start_repo_sync()
# Every finished game's report (its Analytics page) is built automatically for the booklet; no AI involved.
from utility.booklet_worker import start as start_booklet_worker
start_booklet_worker()
if ASSESSMENTS_READY:
    assessment_jobs.start()
if MODEL_ARCHIVE_READY:
    from utility.pregame_worker import start as start_pregame_worker
    start_pregame_worker()
# T-Rank comes from this Mac (barttorvik.com refuses GitHub's servers): at startup and daily, only if out of date.
from utility.torvik_sync import start as start_torvik_sync
start_torvik_sync()

if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", 4000)),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
        threaded=True,
    )



