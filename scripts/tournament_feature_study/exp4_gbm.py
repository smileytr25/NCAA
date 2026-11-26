import sys, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
import lightgbm as lgb   # pip install lightgbm (study only)
from lib import *
FEATURES["ap_pre_sqrt"] = np.sqrt(GAMES.a_ap_pre_votes) - np.sqrt(GAMES.b_ap_pre_votes)
LEAKY = {"kem_change", "pre_gap"}
ALL = [c for c in FEATURES.columns if c not in LEAKY]

def gbm_predict(cols, train_years, test_years, params, base=None):
    """Antisymmetric GBM: train on both orientations, average p(a,b) and 1-p(b,a). Optional base margin as init score."""
    X = FEATURES[cols].to_numpy(float)
    tr, te = np.isin(YEARS, train_years), np.isin(YEARS, test_years)
    Xtr = np.r_[X[tr], -X[tr]]; ytr = np.r_[Y[tr], 1 - Y[tr]]
    init = None
    if base is not None:
        b = base; init = np.r_[b[tr], -b[tr]]
    model = lgb.LGBMClassifier(verbose=-1, **params).fit(Xtr, ytr, init_score=init)
    raw = lambda Z, s: model.predict(Z, raw_score=True) + (s if base is not None else 0)
    z = (raw(X[te], base[te] if base is not None else 0) - raw(-X[te], -base[te] if base is not None else 0)) / 2
    return te, sigmoid(z)

def loyo(cols, params, years=DEV_YEARS, base=None):
    p = np.full(len(Y), np.nan)
    for y in years:
        te, pp = gbm_predict(cols, [t for t in years if t != y], [y], params, base)
        p[te] = pp
    return p

# Logistic base margin as an init score (boosting only learns the residual).
slope = fit_logistic(FEATURES[["margin"]].to_numpy()[np.isin(YEARS, DEV_YEARS)], Y[np.isin(YEARS, DEV_YEARS)], 1e-6)[0]
base = slope * FEATURES.margin.to_numpy()

grid = [dict(n_estimators=n, learning_rate=lr, num_leaves=nl, min_child_samples=mc, subsample=0.8, subsample_freq=1, colsample_bytree=0.5, reg_lambda=5)
        for n in (100, 300) for lr in (0.01, 0.03) for nl in (4, 8) for mc in (20, 60)]
ref = metrics(cv_predict(["margin"]), DEV_YEARS)[0]["log_loss"]
print(f"logistic margin-only dev LOYO log loss {ref:.4f}")
results = []
for i, prm in enumerate(grid):
    for label, cols, b in (("GBM all features", ALL, None), ("GBM residual on margin", [c for c in ALL if c != "margin"], base)):
        m = metrics(loyo(cols, prm, base=b), DEV_YEARS)[0]
        results.append({"model": label, **{k: prm[k] for k in ("n_estimators", "learning_rate", "num_leaves", "min_child_samples")},
                        "dev_ll": m["log_loss"], "dev_auc": m["r1_upset_auc"]})
df = pd.DataFrame(results).sort_values("dev_ll")
print(df.groupby("model").head(3).round(4).to_string(index=False))
