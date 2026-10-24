import json
import numpy as np
import pandas as pd
from scipy.interpolate import interp1d
from modeling.model_prediction import predict_team_points

def build_pregame_features(history_df, team, opponent, game_date, location, net_rankings_df):
    game_date = pd.to_datetime(game_date)
    history = history_df.copy()
    history["date"] = pd.to_datetime(history["date"])
    history = history[history["date"] < game_date]
    rank_lookup = (
        net_rankings_df.sort_values("source_through_date", ascending=False)
        [["team", "net_rank"]].drop_duplicates("team")
    )
    rows = []

    for current_team, current_opponent, current_location in [(team, opponent, location)]:
        team_games = history[history.team == current_team].sort_values("date")
        opponent_games = history[history.team == current_opponent].sort_values("date")

        def mean(series, window=None):
            values = series.tail(window) if window else series
            return values.mean()

        team_ranks = rank_lookup.loc[rank_lookup.team == current_team, "net_rank"]
        opponent_ranks = rank_lookup.loc[rank_lookup.team == current_opponent, "net_rank"]
        team_rank = team_ranks.iloc[0] if not team_ranks.empty else 200
        opponent_rank = opponent_ranks.iloc[0] if not opponent_ranks.empty else 200
        
        rows.append({
            "team_net_rank": team_rank,
            "opponent_net_rank": opponent_rank,
            "diff_net_rank": team_rank - opponent_rank,
            "location": {"home": 1, "away": 0}.get(current_location, 0.5),
            **{
                f"team_{stat}_{suffix}": mean(team_games[f"team_{stat}"], window)
                for stat in ("poss", "ortg", "drtg")
                for suffix, window in (("pre_game", None), ("last_3", 3), ("last_5", 5))
            },
            **{
                f"opponent_{stat}_{suffix}": mean(opponent_games[f"team_{stat}"], window)
                for stat in ("poss", "ortg", "drtg")
                for suffix, window in (("pre_game", None), ("last_3", 3), ("last_5", 5))
            },
        })
    return pd.DataFrame(rows)


def get_team_pts_prediction(team, opponent, gamedate, location, history_df, net_rankings_df):
    features = build_pregame_features(history_df, team, opponent, gamedate, location, net_rankings_df)
    team_prediction = predict_team_points(features, team, opponent)
    opponent_location = {"home": "away", "away": "home", "neutral": "neutral"}.get(location, "neutral")
    opponent_features = build_pregame_features(history_df, opponent, team, gamedate, opponent_location, net_rankings_df)
    opponent_prediction = predict_team_points(opponent_features, opponent, team)
    return team_prediction, opponent_prediction

def get_or_create_prediction(team, opponent, gamedate, location, conn, history_df, net_rankings_df):
    gamedate = pd.to_datetime(gamedate).date()
    with conn.cursor() as cursor:
        cursor.execute(
            "SELECT prediction_json FROM game_point_predictions "
            "WHERE team=%s AND opponent=%s AND gamedate=%s AND location=%s",
            (team, opponent, gamedate, location),
        )

        row = cursor.fetchone()
        
        if row:
            return json.loads(row[0]) if isinstance(row[0], str) else row[0]
        
        team_prediction, opponent_prediction = get_team_pts_prediction(team, opponent, gamedate, location, history_df, net_rankings_df)
        result = {team: team_prediction, opponent: opponent_prediction, "method": "trained_model"}
        
        cursor.execute(
            "INSERT INTO game_point_predictions "
            "(team, opponent, gamedate, location, prediction_json) VALUES (%s,%s,%s,%s,%s)",
            (team, opponent, gamedate, location, json.dumps(result)),
        )

    conn.commit()
    return result

def get_or_create_metrics(team, opponent, gamedate, conn, n_samples=20000, sims=200, blowout_margin=15.0):
    gamedate = pd.to_datetime(gamedate).date()
    with conn.cursor() as cursor:
        cursor.execute(
            "SELECT metrics_json FROM game_distribution_metrics WHERE "
            "team=%s AND opponent=%s AND gamedate=%s AND n_samples=%s AND sims=%s AND blowout_margin=%s",
            (team, opponent, gamedate, n_samples, sims, blowout_margin),
        )

        row = cursor.fetchone()

    return json.loads(row[0]) if row else None

def store_metrics(team, opponent, gamedate, metrics, conn, n_samples=20000, sims=200, blowout_margin=15.0):
    gamedate = pd.to_datetime(gamedate).date()
    with conn.cursor() as cursor:
        cursor.execute(
            "INSERT INTO game_distribution_metrics "
            "(team, opponent, gamedate, n_samples, sims, blowout_margin, metrics_json) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT "
            "(team, opponent, gamedate, n_samples, sims, blowout_margin) "
            "DO UPDATE SET metrics_json=EXCLUDED.metrics_json",
            (team, opponent, gamedate, n_samples, sims, blowout_margin, json.dumps(metrics)),
        )

    conn.commit()

def _distribution(values):
    return {f"p{p}": float(np.percentile(values, p)) for p in (5, 10, 25, 50, 75, 90, 95)}

def matchup_distribution_metrics(game_result, n_samples=20000, sims=200, blowout_margin=15.0):
    teams = [team for team in game_result if isinstance(game_result[team], dict) and "median_pts" in game_result[team]]
    team_a, team_b = teams
    med_a, med_b = game_result[team_a]["median_pts"], game_result[team_b]["median_pts"]
    favorite = team_a if med_a > med_b else team_b
    underdog = team_b if favorite == team_a else team_a
    quantiles = np.array([0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95])

    def sample(team_data, count):
        points = np.array([team_data[f"q{q}"] if q != 50 else team_data["median_pts"] for q in (5, 10, 25, 50, 75, 90, 95)])
        return interp1d(quantiles, points, bounds_error=False, fill_value=(points[0], points[-1]))(
            np.random.uniform(quantiles.min(), quantiles.max(), count)
        )

    win_probs, spreads, upset_probs, blowout_probs = [], [], [], []
    for _ in range(sims):
        a = sample(game_result[team_a], n_samples // sims)
        b = sample(game_result[team_b], n_samples // sims)
        margin = a - b
        win_probs.append(np.mean(margin > 0))
        spreads.append(np.median(margin))
        upset_probs.append(np.mean(b > a) if favorite == team_a else np.mean(a > b))
        blowout_probs.append(np.mean(margin >= blowout_margin) if favorite == team_a else np.mean(-margin >= blowout_margin))

    return {
        "favorite": favorite, "underdog": underdog,
        "win_probability": {team_a: _distribution(win_probs), team_b: {k: 1 - v for k, v in _distribution(win_probs).items()}},
        "spread_estimate": {"median": float(np.median(spreads)), "distribution": _distribution(spreads)},
        "upset_risk": {"median": float(np.median(upset_probs)), "distribution": _distribution(upset_probs)},
        "blowout_probability": {"margin": blowout_margin, "median": float(np.median(blowout_probs)), "distribution": _distribution(blowout_probs)},
    }
