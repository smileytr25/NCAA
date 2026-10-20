"""Load the current team-points models and produce calibrated predictions."""

import os
from pathlib import Path

import boto3
import joblib
import numpy as np
from dotenv import load_dotenv

load_dotenv()

MODEL_DIR = Path("models")
MODEL_DIR.mkdir(exist_ok=True)
MODEL_FILES = [
    *(f"team_points_q{q:02d}.joblib" for q in (5, 10, 25, 50, 75, 90, 95)),
    "team_points_features.joblib",
    "conformal_delta_50.joblib",
    "conformal_delta_80.joblib",
    "conformal_delta_90.joblib",
]

def download_models():
    required = os.environ.get("R2_BUCKET")
    if not required:
        return

    endpoint = f"https://{os.environ['CLOUDFLARE_ACCOUNT_ID']}.r2.cloudflarestorage.com"
    client = boto3.client(
        "s3", endpoint_url=endpoint,
        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
    )

    for filename in MODEL_FILES:
        target = MODEL_DIR / filename
        if not target.exists():
            client.download_file(required, f"models/latest/{filename}", str(target))

def load_models():
    download_models()
    models = {
        q: joblib.load(MODEL_DIR / f"team_points_q{q:02d}.joblib")
        for q in (5, 10, 25, 50, 75, 90, 95)
    }

    return (
        models,
        joblib.load(MODEL_DIR / "team_points_features.joblib"),
        joblib.load(MODEL_DIR / "conformal_delta_50.joblib"),
        joblib.load(MODEL_DIR / "conformal_delta_80.joblib"),
        joblib.load(MODEL_DIR / "conformal_delta_90.joblib"),
    )

def predict_team_points(X, team=None, opponent=None):
    models, feature_columns, delta_50, delta_80, delta_90 = load_models()
    X = X[feature_columns]
    raw = {q: np.maximum(0, np.expm1(model.predict(X))) for q, model in models.items()}
    q25 = np.minimum(raw[25] - delta_50, raw[50])
    q75 = np.maximum(raw[75] + delta_50, raw[50])
    q10 = np.minimum(raw[10] - delta_80, q25)
    q90 = np.maximum(raw[90] + delta_80, q75)
    q5 = np.minimum(raw[5] - delta_90, q10)
    q95 = np.maximum(raw[95] + delta_90, q90)
    
    return {
        "team": team, "opponent": opponent, "median_pts": float(raw[50][0]),
        "q5": float(max(0, q5[0])), "q10": float(max(0, q10[0])),
        "q25": float(max(0, q25[0])), "q75": float(q75[0]),
        "q90": float(q90[0]), "q95": float(q95[0]),
        "range_50": [float(max(0, q25[0])), float(q75[0])],
        "range_80": [float(max(0, q10[0])), float(q90[0])],
        "range_90": [float(max(0, q5[0])), float(q95[0])],
    }
