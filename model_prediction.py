import os 
from pathlib import Path
import boto3 
import joblib 
import numpy as np
from dotenv import load_dotenv

load_dotenv()

MODEL_DIR = Path("models")
MODEL_DIR.mkdir(exist_ok=True)

R2_BUCKET = os.environ["R2_BUCKET"]
R2_ENDPOINT = f"https://{os.environ['CLOUDFLARE_ACCOUNT_ID']}.r2.cloudflarestorage.com"

s3 = boto3.client(
    "s3",
    endpoint_url=R2_ENDPOINT,
    aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
    aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
    region_name="auto"
)

MODEL_FILES = [
    "team_points_q05.joblib",
    "team_points_q10.joblib",
    "team_points_q25.joblib",
    "team_points_q50.joblib",
    "team_points_q75.joblib",
    "team_points_q90.joblib",
    "team_points_q95.joblib",
    "team_points_features.joblib",
    "conformal_delta_50.joblib",
    "conformal_delta_80.joblib",
    "conformal_delta_90.joblib",
]

for filename in MODEL_FILES:
    s3.download_file(
        R2_BUCKET,
        f"models/latest/{filename}",
        str(MODEL_DIR / filename)
    )

quantiles = [5, 10, 25, 50, 75, 90, 95]
models = {
    quantile: joblib.load(MODEL_DIR / f"team_points_q{quantile:02d}.joblib")
    for quantile in quantiles
}

feature_columns = joblib.load(MODEL_DIR / "team_points_features.joblib")

CONFORMAL_DELTA_50 = joblib.load(MODEL_DIR / "conformal_delta_50.joblib")
CONFORMAL_DELTA_80 = joblib.load(MODEL_DIR / "conformal_delta_80.joblib")
CONFORMAL_DELTA_90 = joblib.load(MODEL_DIR / "conformal_delta_90.joblib")


def predict_team_points(X, team=None, opponent=None):
    X = X[feature_columns]
    raw = {
        quantile: np.maximum(0, np.expm1(model.predict(X)))
        for quantile, model in models.items()
    }

    q25 = np.minimum(raw[25] - CONFORMAL_DELTA_50, raw[50])
    q75 = np.maximum(raw[75] + CONFORMAL_DELTA_50, raw[50])
    q10 = np.minimum(raw[10] - CONFORMAL_DELTA_80, q25)
    q90 = np.maximum(raw[90] + CONFORMAL_DELTA_80, q75)
    q5 = np.minimum(raw[5] - CONFORMAL_DELTA_90, q10)
    q95 = np.maximum(raw[95] + CONFORMAL_DELTA_90, q90)

    result = {
        "team": team,
        "opponent": opponent,
        "median_pts": float(raw[50][0]),
        "q5": float(max(0, q5[0])),
        "q10": float(max(0, q10[0])),
        "q25": float(max(0, q25[0])),
        "q75": float(q75[0]),
        "q90": float(q90[0]),
        "q95": float(q95[0]),
        "range_50": [float(max(0, q25[0])), float(q75[0])],
        "range_80": [float(max(0, q10[0])), float(q90[0])],
        "range_90": [float(max(0, q5[0])), float(q95[0])],
    }
    return result

