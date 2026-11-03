import json
import hashlib
import numpy as np
import pandas as pd
from scipy.interpolate import interp1d
from modeling.model_prediction import predict_team_points, load_models, MODEL_DIR
from modeling.adjusted_efficiency import AdjustedEfficiencyModel, MODEL_VERSION

PREDICTION_CACHE_VERSION = 'pregame-v4-early-season'

def build_pregame_features(history_df, team, opponent, game_date, location, net_rankings_df, adjusted_model=None):
    game_date = pd.to_datetime(game_date) # Ensure datetime type for game_date 

    history = history_df.copy() # Create function copy of history_df
    history["date"] = pd.to_datetime(history["date"]) # Ensure the date column is datetime type 
    history = history[history["date"].lt(game_date) & history.season.eq(history.season.max())] # Filter to only history from most recent season before the game date

    # If the history is empty raise 
    if history.empty:
        raise ValueError("No pregame history is available")

    adjusted_model = adjusted_model or AdjustedEfficiencyModel(history) # Use either the provided model or the default AdjustedEfficiencyModel

    cleaned_history = adjusted_model.history.copy()

    cleaned_history["team_poss"] = cleaned_history["pace"]
    cleaned_history["team_ortg"] = cleaned_history["efficiency"]
    cleaned_history["team_drtg"] = cleaned_history["opponent_pts"] * 100 / cleaned_history["pace"]

    rankings = net_rankings_df.copy()
    for column in ("team", "net_rank", "source_through_date"):
        if column not in rankings:
            rankings[column] = pd.Series(dtype=object)
    if not rankings.empty:
        rankings = rankings[pd.to_datetime(rankings.source_through_date) < game_date]
        if "season" in rankings:
            rankings = rankings[rankings.season == adjusted_model.season]
    rank_lookup = (
        rankings.sort_values("source_through_date", ascending=False)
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
            **{f"team_{key}": value for key, value in adjusted_model.ratings(team).items() if key != "games"},
            **{f"opponent_{key}": value for key, value in adjusted_model.ratings(opponent).items() if key != "games"},
            "diff_adjusted_margin": adjusted_model.ratings(team)["adjusted_margin"] - adjusted_model.ratings(opponent)["adjusted_margin"],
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


def get_team_pts_prediction(team, opponent, gamedate, location, history_df, net_rankings_df, adjusted_model=None):
    history_df = history_df[pd.to_datetime(history_df.date) < pd.to_datetime(gamedate)]
    load_models()
    manifest = json.loads((MODEL_DIR / "model_manifest.json").read_text())
    if pd.Timestamp(manifest["training_through"]) >= pd.Timestamp(gamedate):
        raise FileNotFoundError("Trained artifact includes games after the requested prediction cutoff")
    model = adjusted_model or AdjustedEfficiencyModel(history_df)
    features = build_pregame_features(history_df, team, opponent, gamedate, location, net_rankings_df, model)
    team_prediction = predict_team_points(features, team, opponent)
    opponent_location = {"home": "away", "away": "home", "neutral": "neutral"}.get(location, "neutral")
    opponent_features = build_pregame_features(history_df, opponent, team, gamedate, opponent_location, net_rankings_df, model)
    opponent_prediction = predict_team_points(opponent_features, opponent, team)
    return team_prediction, opponent_prediction

def get_or_create_prediction(team, opponent, gamedate, location, conn, history_df, net_rankings_df, adjusted_model=None, kenpom_rankings=None):
    gamedate = pd.to_datetime(gamedate).date()
    data_through = pd.to_datetime(history_df.date).max().date().isoformat() if not history_df.empty else None
    from utility.util import get_season
    from scraper.roster_scraper import team_resolver
    from modeling.kenpom_prior import eligible_snapshot, estimate_kenpom
    target_season = get_season(gamedate)
    resolve = team_resolver(conn, target_season)
    canonical_team, canonical_opponent = resolve(team), resolve(opponent)
    history_df = history_df.copy()
    if not history_df.empty:
        history_df['team'] = history_df.team.map(resolve)
        history_df['opponent'] = history_df.opponent.map(resolve)
    current = history_df[history_df.season.eq(target_season) & (pd.to_datetime(history_df.date) < pd.Timestamp(gamedate))] if not history_df.empty else history_df
    if {'team_is_d1', 'opponent_is_d1'}.issubset(current.columns):
        current = current[current.team_is_d1 & current.opponent_is_d1]
    if 'gameid' in current:
        current = current.drop_duplicates(['gameid', 'team'])
    counts = current.groupby('team').size().to_dict() if not current.empty else {}
    sparse = min(counts.get(canonical_team, 0), counts.get(canonical_opponent, 0)) < 3
    snapshot = pd.DataFrame()
    if sparse:
        if kenpom_rankings is None:
            from modeling.data import load_pregame_kenpom
            kenpom_rankings = load_pregame_kenpom(conn, gamedate)
        snapshot = eligible_snapshot(kenpom_rankings, gamedate)
        if not snapshot.empty:
            snapshot['team'] = snapshot.team.map(resolve)
    kenpom_date = pd.to_datetime(snapshot.ranking_date).max().date().isoformat() if not snapshot.empty else None
    kenpom_signature = hashlib.sha256(json.dumps(snapshot.to_dict('records'), sort_keys=True, default=str).encode()).hexdigest() if not snapshot.empty else None
    with conn.cursor() as cursor:
        cursor.execute(
            "SELECT prediction_json FROM game_point_predictions "
            "WHERE team=%s AND opponent=%s AND gamedate=%s AND location=%s",
            (team, opponent, gamedate, location),
        )

        row = cursor.fetchone()
        
        if row:
            cached = json.loads(row[0]) if isinstance(row[0], str) else row[0]
            if (cached.get("model_version") == MODEL_VERSION
                    and cached.get('prediction_version') == PREDICTION_CACHE_VERSION
                    and cached.get('input_history_through') == data_through
                    and cached.get('input_kenpom_date') == kenpom_date
                    and cached.get('input_kenpom_signature') == kenpom_signature):
                return cached
        
        from botocore.exceptions import BotoCoreError, ClientError
        net_rankings_df = net_rankings_df.copy()
        if "team" in net_rankings_df:
            net_rankings_df["team"] = net_rankings_df.team.map(resolve)
        result = None
        if sparse:
            try:
                result = estimate_kenpom(canonical_team, canonical_opponent, gamedate, location, snapshot, history_df)
            except ValueError:
                # If a current KenPom pair is unavailable, retain an explicitly
                # labeled previous-season estimate instead of discarding all
                # history as soon as the first new-season game is scraped.
                past = history_df[history_df.season < target_season] if not history_df.empty else history_df
                model = AdjustedEfficiencyModel(past)
                result = model.estimate(canonical_team, canonical_opponent, location)
                result.update(method='prior_season', source_season=model.season, season=target_season)
        else:
            try:
                team_prediction, opponent_prediction = get_team_pts_prediction(canonical_team, canonical_opponent, gamedate, location, current, net_rankings_df, adjusted_model)
                result = {canonical_team: team_prediction, canonical_opponent: opponent_prediction, "method": "trained_model",
                          "data_through": data_through, "location": location}
            except (FileNotFoundError, ClientError, BotoCoreError, OSError):
                model = adjusted_model if adjusted_model is not None and adjusted_model.season == target_season else AdjustedEfficiencyModel(current)
                result = model.estimate(canonical_team, canonical_opponent, location)
        for canonical, requested in ((canonical_team, team), (canonical_opponent, opponent)):
            if canonical != requested:
                result[requested] = result.pop(canonical)
        result.update(model_version=MODEL_VERSION, prediction_version=PREDICTION_CACHE_VERSION,
                      input_history_through=data_through, input_kenpom_date=kenpom_date,
                      input_kenpom_signature=kenpom_signature,
                      current_season_games={team: counts.get(canonical_team, 0), opponent: counts.get(canonical_opponent, 0)})
        result[team].update(team=team, opponent=opponent)
        result[opponent].update(team=opponent, opponent=team)
        
        cursor.execute(
            "INSERT INTO game_point_predictions "
            "(team, opponent, gamedate, location, prediction_json) VALUES (%s,%s,%s,%s,%s) "
            "ON CONFLICT (team,opponent,gamedate) DO UPDATE SET location=EXCLUDED.location, prediction_json=EXCLUDED.prediction_json",
            (team, opponent, gamedate, location, json.dumps(result)),
        )

    conn.commit()
    return result


def default_prediction(team, opponent, location="neutral", team_is_d1=True, opponent_is_d1=True):
    """Broad, transparent fallback for teams without usable D-I history."""
    site = {"home": 3.0, "away": -3.0, "neutral": 0.0}.get(location, 0.0)
    if team_is_d1 and not opponent_is_d1:
        expected = {team: max(0.0, 78.0 + site / 2), opponent: max(0.0, 56.0 - site / 2)}
    elif opponent_is_d1 and not team_is_d1:
        expected = {team: max(0.0, 56.0 + site / 2), opponent: max(0.0, 78.0 - site / 2)}
    else:
        expected = {team: max(0.0, 68.0 + site / 2), opponent: max(0.0, 68.0 - site / 2)}
    result = {}
    for name, other in ((team, opponent), (opponent, team)):
        median = round(expected[name], 1)
        result[name] = {"team": name, "opponent": other, "median_pts": median,
                        "games_used": 0, "adjusted_margin": 0.0,
                        "q5": round(max(0.0, median - 20.0), 1),
                        "q10": round(max(0.0, median - 15.0), 1),
                        "q25": round(max(0.0, median - 8.0), 1),
                        "q75": round(median + 8.0, 1), "q90": round(median + 15.0, 1),
                        "q95": round(median + 20.0, 1), "method": "division_default"}
    result.update(method="division_default", model_version=MODEL_VERSION, prediction_version=PREDICTION_CACHE_VERSION, location=location)
    return result

def prediction_signature(prediction):
    return hashlib.sha256(json.dumps(prediction, sort_keys=True).encode()).hexdigest()


def get_or_create_metrics(team, opponent, gamedate, conn, n_samples=20000, sims=200, blowout_margin=15.0, prediction=None):
    gamedate = pd.to_datetime(gamedate).date()
    with conn.cursor() as cursor:
        cursor.execute(
            "SELECT metrics_json FROM game_distribution_metrics WHERE "
            "team=%s AND opponent=%s AND gamedate=%s AND n_samples=%s AND sims=%s AND blowout_margin=%s",
            (team, opponent, gamedate, n_samples, sims, blowout_margin),
        )

        row = cursor.fetchone()

    if not row:
        return None
    result = json.loads(row[0]) if isinstance(row[0], str) else row[0]
    if result.get("model_version") != MODEL_VERSION:
        return None
    if prediction is not None and result.get('prediction_signature') != prediction_signature(prediction):
        return None
    return result

def store_metrics(team, opponent, gamedate, metrics, conn, n_samples=20000, sims=200, blowout_margin=15.0, prediction=None):
    metrics["model_version"] = MODEL_VERSION
    if prediction is not None:
        metrics['prediction_signature'] = prediction_signature(prediction)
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


def apply_ranking_perspective(metrics, team_a, team_b, rank_a=None, rank_b=None):
    """Re-label upset risk so it means the lower-ranked team's win chance."""
    def numeric(value):
        try:
            value = float(value)
            return value if value > 0 else None
        except (TypeError, ValueError):
            return None

    a_rank, b_rank = numeric(rank_a), numeric(rank_b)
    if a_rank is None and b_rank is None:
        return metrics
    if b_rank is None or (a_rank is not None and a_rank < b_rank):
        ranking_favorite, ranking_underdog = team_a, team_b
    else:
        ranking_favorite, ranking_underdog = team_b, team_a
    win_distribution = metrics.get("win_probability", {}).get(ranking_underdog)
    if win_distribution:
        metrics = dict(metrics)
        metrics["favorite"] = ranking_favorite
        metrics["underdog"] = ranking_underdog
        metrics["upset_risk"] = {"median": float(win_distribution.get("p50", metrics.get("upset_risk", {}).get("median", 0.0))),
                                  "distribution": win_distribution}
    return metrics
