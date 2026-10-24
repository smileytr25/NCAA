from enum import CONFORM
from operator import is_
import psycopg2
from flask import Flask, request, jsonify, Response
from flask_cors import CORS 
from platform_api import platform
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
conferences_df = pd.read_sql("SELECT * FROM conferences", conn)
ap_poll = pd.read_sql("SELECT * FROM current_ap", conn)
logo_images_df = pd.read_sql("SELECT * FROM logo_images", conn)
player_photos_df = pd.read_sql("SELECT * FROM player_photos", conn)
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
app.register_blueprint(platform)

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
    rows = player_photos_df
    if player:
        rows = rows[rows.player.eq(player)]
    if team:
        rows = rows[rows.team.eq(team)]
    return jsonify(rows[["player", "team", "photo_url"]].drop_duplicates().to_dict("records"))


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


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", 4000)),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
    )



