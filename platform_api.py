"""Read-only, live Neon endpoints for the React platform.

These routes query Postgres per request so scheduled scraper updates appear without
restarting Flask. The older routes in api.py remain available for compatibility.
"""

from contextlib import closing
from datetime import date, datetime
from decimal import Decimal
import math

from flask import Blueprint, jsonify, request
from botocore.exceptions import BotoCoreError, ClientError
from psycopg2.extras import RealDictCursor

from utility.db import get_db_connection


platform = Blueprint("platform", __name__, url_prefix="/api")


def _logo_sql(team_column):
    """Look up a team logo through the canonical aliases stored in Neon."""
    return f"""(
        SELECT li.logo_url FROM logo_images li
        LEFT JOIN name_mappings nm ON nm.mapping_type = 'team' AND nm.source = 'logo'
          AND ((nm.source_name = li.name AND nm.canonical_name = {team_column})
            OR (nm.canonical_name = li.name AND nm.source_name = {team_column}))
        WHERE li.name = {team_column} OR nm.source_name IS NOT NULL
        ORDER BY (li.name = {team_column}) DESC, li.season DESC LIMIT 1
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
        FROM conferences c WHERE c.conference <> 'Not D1'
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


@platform.get("/overview")
def overview():
    summary = _query("""
        SELECT (SELECT MAX(date) FROM games) AS latest_game_date,
               (SELECT COUNT(*) FROM games WHERE date = (SELECT MAX(date) FROM games)) AS latest_game_count,
               (SELECT COUNT(DISTINCT team) FROM conferences WHERE conference <> 'Not D1') AS team_count,
               (SELECT MAX(source_through_date) FROM net_rankings) AS net_through_date
    """, one=True)
    top_25 = _query(f"""
        SELECT rank, team, wins, losses,
               {_logo_sql('a.team')} AS logo_url
        FROM current_ap a ORDER BY rank LIMIT 8
    """)
    ranking_label = "AP Top 25"
    if not top_25:
        top_25 = _query(f"""
            SELECT net_rank AS rank, team, wins, losses,
                   {_logo_sql('n.team')} AS logo_url
            FROM net_rankings n
            WHERE ranking_date = (SELECT MAX(ranking_date) FROM net_rankings)
            ORDER BY net_rank LIMIT 8
        """)
        top_25 = _canonicalize_rankings(top_25)
        ranking_label = "NET leaders"
    recent = _query(f"""
        SELECT gameid, date, home_team, away_team, home_points, away_points, home_rank, away_rank,
               {_logo_sql('g.home_team')} AS home_logo,
               {_logo_sql('g.away_team')} AS away_logo
        FROM games g ORDER BY date DESC, gameid DESC LIMIT 6
    """)
    return jsonify({"summary": summary, "top_25": top_25, "ranking_label": ranking_label, "recent_games": recent})


@platform.get("/games/calendar")
def games_calendar():
    return jsonify(_query("""
        SELECT (SELECT MIN(date) FROM games) AS min_date,
               GREATEST((SELECT MAX(date) FROM games), (SELECT MAX(date) FROM schedule)) AS max_date,
               (SELECT MAX(date) FROM games) AS latest_result_date
    """, one=True))


@platform.get("/games/day")
def games_day():
    target = _date_arg()
    if target is None:
        return jsonify({"error": "date must use YYYY-MM-DD format"}), 400

    games = _query(f"""
        SELECT g.*,
               {_logo_sql('g.home_team')} AS home_logo,
               {_logo_sql('g.away_team')} AS away_logo
        FROM games g WHERE g.date = %s ORDER BY gameid
    """, (target,))
    players = _query("""
        SELECT pb.*,
               (SELECT photo_url FROM player_photos pp
                WHERE pp.player = pb.player AND pp.team = pb.team
                ORDER BY pp.season DESC LIMIT 1) AS photo_url
        FROM players_box pb WHERE pb.date = %s AND pb.player <> 'School Totals'
        ORDER BY pts DESC NULLS LAST, player
    """, (target,))
    scheduled = _query(f"""
        SELECT s.gameid, s.date, s.team AS away_team, s.opponent AS home_team,
               s.team_rank AS away_rank, s.opponent_rank AS home_rank,
               {_logo_sql('s.team')} AS away_logo,
               {_logo_sql('s.opponent')} AS home_logo
        FROM schedule s WHERE s.date = %s AND s.location = 'away'
          AND NOT EXISTS (SELECT 1 FROM games g WHERE g.gameid = s.gameid)
        ORDER BY s.gameid
    """, (target,))
    return jsonify({"date": target.isoformat(), "games": games, "players": players, "scheduled": scheduled})


@platform.get("/games/<gameid>")
def game_detail(gameid):
    game = _query(f"""
        SELECT g.*,
               {_logo_sql('g.home_team')} AS home_logo,
               {_logo_sql('g.away_team')} AS away_logo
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
    players = _query("""
        SELECT pb.*,
               (SELECT photo_url FROM player_photos pp WHERE pp.player = pb.player AND pp.team = pb.team
                ORDER BY pp.season DESC LIMIT 1) AS photo_url
        FROM players_box pb WHERE pb.gameid = %s AND pb.player <> 'School Totals'
        ORDER BY team, pts DESC NULLS LAST
    """, (gameid,))
    return jsonify({"game": game, "players": players})


@platform.get("/teams")
def teams_directory():
    query = request.args.get("q", "").strip()
    rows = _query(f"""
        SELECT DISTINCT c.team, c.conference,
               {_logo_sql('c.team')} AS logo_url
        FROM conferences c
        WHERE c.conference <> 'Not D1' AND c.team ILIKE %s
        ORDER BY c.team LIMIT 400
    """, (f"%{query}%",))
    return jsonify(rows)


@platform.get("/teams/<path:team>")
def team_detail(team):
    team_row = _query(f"""
        SELECT c.team, c.conference,
               {_logo_sql('c.team')} AS logo_url,
               (SELECT n.net_rank FROM net_rankings n
                LEFT JOIN name_mappings nm ON nm.mapping_type = 'team' AND nm.source = 'net' AND nm.source_name = n.team
                WHERE n.team = c.team OR nm.canonical_name = c.team
                   OR regexp_replace(n.team, ' St\\.$', ' State') = c.team
                ORDER BY n.ranking_date DESC, n.source_through_date DESC LIMIT 1) AS net_rank,
               (SELECT rank FROM current_ap a WHERE a.team = c.team ORDER BY poll_id DESC LIMIT 1) AS ap_rank
        FROM conferences c WHERE c.team = %s LIMIT 1
    """, (team,), one=True)
    if team_row is None:
        return jsonify({"error": "Team not found"}), 404
    stats = _query("""
        SELECT COUNT(*) AS games, COALESCE(SUM(team_win), 0) AS wins,
               COALESCE(SUM(team_loss), 0) AS losses,
               ROUND(AVG(team_pts)::numeric, 1) AS points,
               ROUND(AVG(opponent_pts)::numeric, 1) AS points_allowed,
               ROUND(AVG(team_trb)::numeric, 1) AS rebounds,
               ROUND(AVG(team_ast)::numeric, 1) AS assists,
               ROUND(AVG(team_ortg)::numeric, 1) AS offensive_rating,
               ROUND(AVG(team_drtg)::numeric, 1) AS defensive_rating,
               ROUND(AVG(team_netrtg)::numeric, 1) AS net_rating
        FROM matchups WHERE team = %s AND season = (SELECT MAX(season) FROM matchups WHERE team = %s)
    """, (team, team), one=True)
    rank_row = _query("""
        WITH averages AS (
            SELECT m.team, c.conference, COUNT(*) AS games,
                   AVG(m.team_pts) AS points, AVG(m.opponent_pts) AS points_allowed,
                   AVG(m.team_trb) AS rebounds, AVG(m.team_ast) AS assists,
                   AVG(m.team_ortg) AS offensive_rating,
                   AVG(m.team_drtg) AS defensive_rating,
                   AVG(m.team_netrtg) AS net_rating
            FROM matchups m JOIN conferences c ON c.team = m.team
            WHERE c.conference <> 'Not D1'
              AND m.season = (SELECT MAX(season) FROM matchups)
            GROUP BY m.team, c.conference HAVING COUNT(*) >= 3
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
        SELECT g.gameid, g.date, g.home_team, g.away_team, g.home_points, g.away_points, g.home_rank, g.away_rank,
               {_logo_sql('g.home_team')} AS home_logo, {_logo_sql('g.away_team')} AS away_logo
        FROM games g WHERE g.home_team = %s OR g.away_team = %s ORDER BY g.date DESC LIMIT 10
    """, (team, team))
    upcoming = _query(f"""
        SELECT s.date, s.gameid, s.team, s.opponent, s.location, s.team_rank, s.opponent_rank,
               {_logo_sql('s.opponent')} AS opponent_logo
        FROM schedule s WHERE s.team = %s AND s.date >= CURRENT_DATE
        ORDER BY s.date LIMIT 8
    """, (team,))
    roster = _query("""
        SELECT pb.player, COUNT(*) AS gp,
               ROUND(AVG(pb.pts)::numeric, 1) AS pts,
               ROUND(AVG(pb.trb)::numeric, 1) AS trb,
               ROUND(AVG(pb.ast)::numeric, 1) AS ast,
               (SELECT photo_url FROM player_photos pp WHERE pp.player = pb.player AND pp.team = pb.team
                ORDER BY pp.season DESC LIMIT 1) AS photo_url,
               RANK() OVER (ORDER BY AVG(pb.pts) DESC NULLS LAST) AS scoring_rank
        FROM players_box pb WHERE pb.team = %s AND pb.player <> 'School Totals'
          AND pb.date >= COALESCE((SELECT MIN(date) FROM games WHERE season = (SELECT MAX(season) FROM games)), '1900-01-01')
        GROUP BY pb.player, pb.team ORDER BY pts DESC NULLS LAST LIMIT 20
    """, (team,))
    return jsonify({"team": team_row, "stats": stats, "stat_ranks": stat_ranks, "recent_games": recent, "upcoming_games": upcoming, "roster": roster})


@platform.get("/players")
def players_directory():
    query = request.args.get("q", "").strip()
    rows = _query("""
        SELECT pb.player, pb.team, c.conference, COUNT(*) AS gp,
               ROUND(AVG(pb.pts)::numeric, 1) AS pts,
               ROUND(AVG(pb.trb)::numeric, 1) AS trb,
               ROUND(AVG(pb.ast)::numeric, 1) AS ast,
               (SELECT photo_url FROM player_photos pp WHERE pp.player = pb.player AND pp.team = pb.team
                ORDER BY pp.season DESC LIMIT 1) AS photo_url
        FROM players_box pb LEFT JOIN conferences c ON c.team = pb.team
        WHERE pb.player <> 'School Totals' AND (pb.player ILIKE %s OR pb.team ILIKE %s)
          AND c.conference IS NOT NULL AND c.conference <> 'Not D1'
          AND pb.gameid IN (SELECT gameid FROM games WHERE season = (SELECT MAX(season) FROM games))
        GROUP BY pb.player, pb.team, c.conference
        ORDER BY gp DESC, pb.player LIMIT 80
    """, (f"%{query}%", f"%{query}%"))
    return jsonify(rows)


@platform.get("/players/<path:player>")
def player_detail(player):
    team = request.args.get("team", "")
    summary = _query("""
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
               (SELECT photo_url FROM player_photos pp WHERE pp.player = pb.player AND pp.team = pb.team
                ORDER BY pp.season DESC LIMIT 1) AS photo_url
        FROM players_box pb LEFT JOIN conferences c ON c.team = pb.team
        WHERE pb.player = %s AND (%s = '' OR pb.team = %s)
          AND pb.gameid IN (SELECT gameid FROM games WHERE season = (SELECT MAX(season) FROM games))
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
            FROM players_box pb JOIN conferences c ON c.team = pb.team
            WHERE c.conference <> 'Not D1' AND pb.player <> 'School Totals'
              AND pb.gameid IN (SELECT gameid FROM games WHERE season = (SELECT MAX(season) FROM games))
            GROUP BY pb.player, pb.team, c.conference HAVING COUNT(*) >= 3
        ), ranked AS (SELECT player, team, fg_pct, fg3_pct, {rank_columns} FROM averages)
        SELECT * FROM ranked WHERE player = %s AND team = %s
    """, (summary["player"], summary["team"]), one=True)
    ranks = {stat: {scope: rank_row[f"{stat}_{scope}"] for scope in ("team", "conference", "national")}
             for stat in rank_stats if stat not in ("fg_pct", "fg3_pct") or rank_row[stat] is not None} if rank_row else {}
    games = _query("""
        SELECT gameid, date, team, opponent, result, role, mp, pts, trb, ast, stl, blk, fgm, fga, fg3m, fg3a, ftm, fta
        FROM players_box WHERE player = %s AND team = %s
          AND gameid IN (SELECT gameid FROM games WHERE season = (SELECT MAX(season) FROM games))
        ORDER BY date DESC LIMIT 20
    """, (summary["player"], summary["team"]))
    return jsonify({"player": summary, "ranks": ranks, "games": games})


@platform.get("/rankings")
def rankings():
    source = request.args.get("source", "net")
    if source == "ap":
        rows = _query(f"""
            SELECT rank, team, wins, losses, points, poll_date AS through_date,
                   {_logo_sql('a.team')} AS logo_url
            FROM current_ap a ORDER BY rank
        """)
    elif source == "kenpom":
        rows = _query(f"""
            SELECT kenpom_rank AS rank, team, conference, record, net_rating, off_rating, def_rating, tempo,
                   ranking_date AS through_date,
                   {_logo_sql('k.team')} AS logo_url
            FROM kenpom_rankings k
            WHERE ranking_date = (SELECT MAX(ranking_date) FROM kenpom_rankings)
            ORDER BY kenpom_rank
        """)
    elif source == "net":
        rows = _query(f"""
            SELECT net_rank AS rank, team, conference, wins, losses,
                   quad1_wins, quad1_losses, quad2_wins, quad2_losses,
                   source_through_date AS through_date,
                   {_logo_sql('n.team')} AS logo_url
            FROM net_rankings n
            WHERE ranking_date = (SELECT MAX(ranking_date) FROM net_rankings)
            ORDER BY net_rank
        """)
        rows = _canonicalize_rankings(rows)
    else:
        return jsonify({"error": "source must be net, kenpom, or ap"}), 400
    return jsonify({"source": source, "through_date": rows[0]["through_date"] if rows else None, "rows": rows})


LEADER_STATS = {
    "pts": "points", "trb": "rebounds", "ast": "assists", "stl": "steals",
    "blk": "blocks", "fg3m": "three_pointers", "team_pts": "points",
    "team_trb": "rebounds", "team_ast": "assists", "team_netrtg": "net_rating",
}


@platform.get("/leaders")
def leaders():
    scope = request.args.get("scope", "players")
    stat = request.args.get("stat", "pts")
    conference = request.args.get("conference", "")
    if stat not in LEADER_STATS or (scope == "players" and stat.startswith("team_")) or (scope == "teams" and not stat.startswith("team_")):
        return jsonify({"error": "Invalid scope or stat"}), 400
    if scope == "players":
        rows = _query(f"""
            SELECT pb.player AS name, pb.team, c.conference, COUNT(*) AS games,
                   ROUND(AVG(pb.{stat})::numeric, 1) AS value,
                   (SELECT photo_url FROM player_photos pp WHERE pp.player = pb.player AND pp.team = pb.team
                    ORDER BY pp.season DESC LIMIT 1) AS image_url
            FROM players_box pb LEFT JOIN conferences c ON c.team = pb.team
            WHERE pb.player <> 'School Totals' AND (%s = '' OR c.conference = %s)
              AND c.conference IS NOT NULL AND c.conference <> 'Not D1'
              AND pb.date >= COALESCE((SELECT MIN(date) FROM games WHERE season = (SELECT MAX(season) FROM games)), '1900-01-01')
            GROUP BY pb.player, pb.team, c.conference HAVING COUNT(*) >= 3
            ORDER BY value DESC NULLS LAST, games DESC LIMIT 25
        """, (conference, conference))
    else:
        rows = _query(f"""
            SELECT m.team AS name, c.conference, COUNT(*) AS games,
                   ROUND(AVG(m.{stat})::numeric, 1) AS value,
                   {_logo_sql('m.team')} AS image_url
            FROM matchups m LEFT JOIN conferences c ON c.team = m.team
            WHERE (%s = '' OR c.conference = %s)
              AND c.conference IS NOT NULL AND c.conference <> 'Not D1'
              AND m.season = (SELECT MAX(season) FROM matchups)
            GROUP BY m.team, c.conference HAVING COUNT(*) >= 3
            ORDER BY value DESC NULLS LAST, games DESC LIMIT 25
        """, (conference, conference))
    return jsonify({"scope": scope, "stat": stat, "label": LEADER_STATS[stat], "rows": rows})


@platform.get("/conferences")
def conferences():
    return jsonify(_query("SELECT DISTINCT conference FROM conferences WHERE conference IS NOT NULL AND conference <> 'Not D1' ORDER BY conference"))


@platform.get("/conferences/<path:name>/standings")
def conference_standings(name):
    rows = _query(f"""
        SELECT m.team,
               SUM(m.team_win) AS wins, SUM(m.team_loss) AS losses,
               SUM(m.team_win) FILTER (WHERE oc.conference = %s) AS conference_wins,
               SUM(m.team_loss) FILTER (WHERE oc.conference = %s) AS conference_losses,
               (SELECT rank FROM current_ap a WHERE a.team = m.team ORDER BY poll_id DESC LIMIT 1) AS ap_rank,
               {_logo_sql('m.team')} AS logo_url
        FROM matchups m
        JOIN conferences c ON c.team = m.team
        LEFT JOIN conferences oc ON oc.team = m.opponent
        WHERE c.conference = %s AND m.season = (SELECT MAX(season) FROM matchups)
        GROUP BY m.team ORDER BY conference_wins DESC NULLS LAST, conference_losses, wins DESC
    """, (name, name, name))
    return jsonify({"conference": name, "rows": rows})


@platform.get("/bracket/watchlist")
def bracket_watchlist():
    rows = _query(f"""
        SELECT net_rank AS rank, team, conference, wins, losses, source_through_date AS through_date,
               {_logo_sql('n.team')} AS logo_url
        FROM net_rankings n
        WHERE ranking_date = (SELECT MAX(ranking_date) FROM net_rankings)
        ORDER BY net_rank LIMIT 68
    """)
    rows = _canonicalize_rankings(rows)
    return jsonify({"through_date": rows[0]["through_date"] if rows else None, "rows": rows})


@platform.get("/bracket/projection")
def bracket_projection():
    from utility.bracket_projection import build_projection

    rows = _query(f"""
        SELECT n.net_rank, n.team, n.conference, n.wins, n.losses,
               n.source_through_date AS through_date, {_logo_sql('n.team')} AS logo_url
        FROM net_rankings n
        WHERE n.ranking_date = (SELECT MAX(ranking_date) FROM net_rankings)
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


@platform.get("/matchup/predict")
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
