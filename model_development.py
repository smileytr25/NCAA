"""Build pre-game features, validate quantile models, and save final models."""

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import KFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from utility.db import get_db_connection
from utility.name_normalization import normalize_net_school_names

MODEL_DIR = Path("models")

def gather_data():
    with get_db_connection() as conn:
        matchups = pd.read_sql("SELECT * FROM matchups_w_conferences", conn)
        net_rankings = pd.read_sql("SELECT * FROM net_rankings", conn)
        mappings = pd.read_sql("SELECT * FROM name_mappings", conn)

    net_mapping = (
        mappings.loc[(mappings["mapping_type"] == "team") & (mappings["source"] == "net")]
        .set_index("source_name")["canonical_name"]
        .to_dict()
    )
    net_rankings["team"] = normalize_net_school_names(net_rankings["team"], net_mapping)
    return matchups, net_rankings


def _prior_average(df, group_column, value_column, window=None):
    ordered = df.sort_values([group_column, "date"])
    grouped = ordered.groupby(group_column, sort=False)[value_column]
    
    if window is None:
        values = grouped.expanding().mean().groupby(level=0).shift(1)
    
    else:
        values = grouped.rolling(window, min_periods=1).mean().groupby(level=0).shift(1)
    
    values.index = values.index.droplevel(0)
    return values.reindex(df.index)


def build_features(matchups, net_rankings):
    df = matchups.drop(columns=["gameid", "team_games_before", "opponent_games_before"], errors="ignore").copy()
    df["date"] = pd.to_datetime(df["date"])

    rank_lookup = net_rankings[["team", "net_rank"]].drop_duplicates("team")
    df = df.merge(rank_lookup.rename(columns={"team": "team_lookup", "net_rank": "team_net_rank"}),
                  left_on="team", right_on="team_lookup", how="left").drop(columns="team_lookup")
    
    df = df.merge(rank_lookup.rename(columns={"team": "opponent_lookup", "net_rank": "opponent_net_rank"}),
                  left_on="opponent", right_on="opponent_lookup", how="left").drop(columns="opponent_lookup")
    
    df = df.dropna(subset=["team_net_rank", "opponent_net_rank"])

    features = pd.DataFrame(index=df.index)
    features["team_pts"] = df["team_pts"]
    features["team_net_rank"] = df["team_net_rank"]
    features["opponent_net_rank"] = df["opponent_net_rank"]
    features["diff_net_rank"] = df["team_net_rank"] - df["opponent_net_rank"]
    features["location"] = df["location"].map({"home": 1, "away": 0}).fillna(0.5)

    for side in ("team", "opponent"):
        for stat in ("poss", "ortg", "drtg"):
            for suffix, window in (("pre_game", None), ("last_3", 3), ("last_5", 5)):
                features[f"{side}_{stat}_{suffix}"] = _prior_average(df, side, f"{side}_{stat}", window)
    
    return features

def make_pipeline(alpha):
    return Pipeline([
        ("scaler", StandardScaler()),
        ("model", HistGradientBoostingRegressor(
            loss="quantile", quantile=alpha, learning_rate=0.05, max_depth=6,
            max_iter=600, min_samples_leaf=25, l2_regularization=0.3,
            early_stopping=True, random_state=42,
        )),
    ])

def cv_quantile_preds(alpha, cv, X, y):
    return cross_val_predict(make_pipeline(alpha), X, np.log1p(y), cv=cv)

def train():
    matchups, net_rankings = gather_data()
    features = build_features(matchups, net_rankings).dropna()
    
    X, y = features.drop(columns="team_pts"), features["team_pts"]
    cv = KFold(n_splits=5, shuffle=True, random_state=42)

    predictions = {}
    for alpha in (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95):
        predictions[alpha] = np.maximum(0, np.expm1(cv_quantile_preds(alpha, cv, X, y)))

    # Conformal adjustments widen the nominal intervals using held-out predictions.
    delta_50 = np.quantile(np.maximum(predictions[0.25] - y, y - predictions[0.75]), 0.50)
    delta_80 = np.quantile(np.maximum(predictions[0.10] - y, y - predictions[0.90]), 0.80)
    delta_90 = np.quantile(np.maximum(predictions[0.05] - y, y - predictions[0.95]), 0.90)

    print(f"Rows: {len(features):,}")
    print(f"Median quantile MAE: {mean_absolute_error(y, predictions[0.50]):.3f}")

    MODEL_DIR.mkdir(exist_ok=True)
    for alpha in predictions:
        joblib.dump(make_pipeline(alpha).fit(X, np.log1p(y)), MODEL_DIR / f"team_points_q{int(alpha * 100):02d}.joblib")
    
    joblib.dump(list(X.columns), MODEL_DIR / "team_points_features.joblib")
    joblib.dump(delta_50, MODEL_DIR / "conformal_delta_50.joblib")
    joblib.dump(delta_80, MODEL_DIR / "conformal_delta_80.joblib")
    joblib.dump(delta_90, MODEL_DIR / "conformal_delta_90.joblib")

if __name__ == "__main__":
    train()
