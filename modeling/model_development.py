"""Train quantile models with cutoff-safe opponent-strength features."""

from datetime import date, timedelta
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from utility.db import get_db_connection
from modeling.adjusted_efficiency import AdjustedEfficiencyModel, MODEL_VERSION
from modeling.data import load_history, load_net_rankings
from modeling.game_prediction import build_pregame_features

MODEL_DIR = Path("models") / MODEL_VERSION


def gather_data():
    with get_db_connection() as connection:
        matchups = load_history(connection, date.today() + timedelta(days=1))
        net = load_net_rankings(connection, date.today() + timedelta(days=1))
    return matchups, net


def build_features(matchups, net_rankings, progress=False):
    frame = matchups.copy()
    frame["date"] = pd.to_datetime(frame.date)
    records = []
    days = frame[["season", "date"]].drop_duplicates().sort_values(["season", "date"])
    for index, (season, day) in enumerate(days.itertuples(index=False, name=None)):
        history = frame[(frame.season == season) & (frame.date < day)]
        try:
            model = AdjustedEfficiencyModel(history, season)
        except ValueError:
            continue
        for row in frame[(frame.season == season) & (frame.date == day)].itertuples():
            if model.games.get(row.team, 0) < 3 or model.games.get(row.opponent, 0) < 3:
                continue
            values = build_pregame_features(history, row.team, row.opponent, day, row.location,
                                            net_rankings, model).iloc[0].to_dict()
            records.append({**values, "team_pts": row.team_pts, "date": day})
        if progress and index % 20 == 0:
            print(f"Pregame features {index + 1}/{len(days)} dates · {len(records):,} rows", flush=True)
    return pd.DataFrame(records)


def make_pipeline(alpha):
    return Pipeline([
        ("scaler", StandardScaler()),
        ("model", HistGradientBoostingRegressor(
            loss="quantile", quantile=alpha, learning_rate=0.05,
            max_depth=6, max_iter=600, min_samples_leaf=25,
            l2_regularization=0.3, early_stopping=False, random_state=42,
        )),
    ])


def train():
    matchups, net = gather_data()
    features = build_features(matchups, net, progress=True).dropna()
    if len(features) < 200:
        raise ValueError("At least 200 usable pregame rows are required")
    features = features.sort_values("date")
    dates = features.date.drop_duplicates().sort_values()
    cutoff = dates.iloc[max(1, int(len(dates) * .8))]
    training = features.date < cutoff
    X = features.drop(columns=["team_pts", "date"])
    y = features.team_pts
    predictions = {}
    for alpha in (.05, .10, .25, .50, .75, .90, .95):
        print(f"Validating quantile {alpha:.2f} · holdout starts {cutoff.date()}", flush=True)
        model = make_pipeline(alpha).fit(X[training], np.log1p(y[training]))
        predictions[alpha] = np.maximum(0, np.expm1(model.predict(X[~training])))
    observed = y[~training].to_numpy()
    def delta(low, high, coverage):
        return float(max(0, np.quantile(np.maximum(predictions[low] - observed, observed - predictions[high]), coverage)))
    corrections = {50: delta(.25, .75, .5), 80: delta(.10, .90, .8), 90: delta(.05, .95, .9)}
    mae = float(mean_absolute_error(observed, predictions[.50]))
    print(f"Chronological holdout median MAE: {mae:.3f} · {len(observed):,} rows", flush=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for alpha in predictions:
        print(f"Training final quantile {alpha:.2f}", flush=True)
        joblib.dump(make_pipeline(alpha).fit(X, np.log1p(y)), MODEL_DIR / f"team_points_q{int(alpha*100):02d}.joblib")
    joblib.dump(list(X.columns), MODEL_DIR / "team_points_features.joblib")
    for coverage, correction in corrections.items():
        joblib.dump(correction, MODEL_DIR / f"conformal_delta_{coverage}.joblib")
    manifest = {"feature_version": MODEL_VERSION, "training_through": features.date.max().date().isoformat(),
                "holdout_starts": cutoff.date().isoformat(), "holdout_score_mae": mae, "rows": len(features)}
    (MODEL_DIR / "model_manifest.json").write_text(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    train()
