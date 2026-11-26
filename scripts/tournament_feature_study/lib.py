"""Shared research harness: candidate features, models, leave-one-year-out CV, metrics."""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
GAMES = pd.read_pickle(HERE.parents[1] / ".local" / "feature_study" / "games.pkl")
DEV_YEARS = [y for y in sorted(GAMES.year.unique()) if y <= 2022]
HOLDOUT_YEARS = [2023, 2024, 2025, 2026]

# Team-level columns whose A-minus-B difference is a candidate.
DIFF = ["kem", "bem", "barthag", "kadj_o", "kadj_d", "badj_o", "badj_d", "kadj_t", "win_pct", "efg", "efgd", "ftr", "ftrd", "tov", "tovd",
        "oreb", "dreb", "two_pct", "two_pctd", "three_pct", "three_pctd", "blk", "blked", "ast", "op_ast", "three_rate", "three_rated",
        "avg_hgt", "eff_hgt", "exp", "talent", "ft_pct", "op_ft_pct", "elite_sos", "wab", "seed", "pre_kem", "kem_change", "pre_gap",
        "elo", "net_rpi", "q1_w", "q34_l", "r_score", "b_power", "tr_rating", "tr_sos", "tr_luck", "tr_consistency", "tr_last", "tr_hi", "tr_lo",
        "em_rating", "em_injury_rank", "em_roster_rank", "killshots", "em_tempo", "threes_share", "dunks_share", "close_share",
        "threes_d_share", "rim_d", "five38", "rppf", "npb", "z_rating", "bem_away_neutral", "win_pct_away_neutral", "conf_em",
        "power_conf", "ap_pre_votes", "ap_final_votes", "three_dependence", "school_hist", "coach_ncaa", "coach_f4", "dist", "tz"]


def feature_frame(games=GAMES):
    """Every candidate as an antisymmetric game feature (swapping the teams flips its sign)."""
    f = {}
    for c in DIFF:
        f[c] = games[f"a_{c}"] - games[f"b_{c}"]
    f["margin"] = games.margin
    f["margin_nopace"] = ((games.a_kem - games.b_kem) + (games.a_bem - games.b_bem)) / 2
    f["kenpom_margin"] = (games.a_kem - games.b_kem) * games.pace
    f["torvik_margin"] = (games.a_bem - games.b_bem) * games.pace
    f["log_dist"] = np.log1p(games.a_dist) - np.log1p(games.b_dist)
    # Variance terms: margin scaled by things that make a game more random (upsets more likely at the same margin).
    for name, col in (("three_rate", "three_rate"), ("tempo", "kadj_t"), ("tov", "tov"), ("oreb", "oreb")):
        both = games[f"a_{col}"] + games[f"b_{col}"]
        f[f"margin_x_{name}"] = games.margin * (both - both.mean()) / both.std()
    # Underdog-only style terms, signed so the feature is antisymmetric: the favorite minus the underdog of the style,
    # times the seed gap sign (equal seeds -> 0).
    sign = np.sign(games.gap)
    f["dog_three_rate"] = -sign * (games.b_three_rate - games.b_three_rate.mean())
    f["dog_exp"] = -sign * (games.b_exp - games.b_exp.mean())
    f["round_x_margin"] = games.margin * (np.log2(64 / games["round"]) - 2.5) / 1.7    # does the slope change by round?
    return pd.DataFrame(f).astype(float)


FEATURES = feature_frame()
Y = GAMES.a_won.to_numpy(float)
YEARS = GAMES.year.to_numpy()


def sigmoid(x):
    return 1 / (1 + np.exp(-x))


def log_loss(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def fit_logistic(X, y, l2=1.0, iterations=50):
    """Newton L2 logistic regression with no intercept (the features are antisymmetric)."""
    beta = np.zeros(X.shape[1])
    for _ in range(iterations):
        p = sigmoid(X @ beta)
        w = p * (1 - p) + 1e-9
        step = np.linalg.solve((X.T * w) @ X + l2 * np.eye(len(beta)), X.T @ (y - p) - l2 * beta)
        beta += step
        if np.abs(step).max() < 1e-9:
            break
    return beta


def design(columns, train_mask, frame=FEATURES):
    """Scale each column by its training std (no centering: keeps antisymmetry); missing -> 0."""
    X = frame[list(columns)].to_numpy(float)
    sd = np.nanstd(X[train_mask], axis=0)
    sd[sd == 0] = 1
    X = X / sd
    return np.nan_to_num(X, nan=0.0)


def cv_predict(columns, years=DEV_YEARS, l2=1.0, frame=FEATURES):
    """Leave-one-year-out predictions for games in `years` (trained only on the other `years`)."""
    pool = np.isin(YEARS, years)
    p = np.full(len(Y), np.nan)
    for year in years:
        train, test = pool & (YEARS != year), YEARS == year
        X = design(columns, train, frame)
        beta = fit_logistic(X[train], Y[train], l2)
        p[test] = sigmoid(X[test] @ beta)
    return p


def forward_predict(columns, test_years, train_years=None, l2=1.0, frame=FEATURES):
    """Train once on `train_years` (default: every year before each test year is NOT used — all dev years), predict test years."""
    train_years = train_years or DEV_YEARS
    train = np.isin(YEARS, train_years)
    test = np.isin(YEARS, test_years)
    X = design(columns, train, frame)
    beta = fit_logistic(X[train], Y[train], l2)
    p = np.full(len(Y), np.nan)
    p[test] = sigmoid(X[test] @ beta)
    return p, beta


def auc(score, label):
    order = np.argsort(score)
    ranks = np.empty(len(score))
    ranks[order] = np.arange(1, len(score) + 1)
    pos = label == 1
    n1, n0 = pos.sum(), (~pos).sum()
    return (ranks[pos].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def metrics(p, years, k=8):
    """Overall log loss / Brier / accuracy, and first-round upset ranking quality."""
    m = np.isin(YEARS, years)
    ll = log_loss(p[m], Y[m])
    out = {"log_loss": ll.mean(), "brier": ((p[m] - Y[m]) ** 2).mean(), "accuracy": ((p[m] > .5) == Y[m]).mean()}
    r1 = m & (GAMES["round"].to_numpy() == 64) & (GAMES.gap.to_numpy() > 0)
    upset_p = 1 - p[r1]
    out["r1_upset_auc"] = auc(upset_p, GAMES.upset.to_numpy()[r1])
    # Exclude 8/9 coin flips for a "real upset" AUC (gap >= 3: 7/10 and wider).
    r1w = r1 & (GAMES.gap.to_numpy() >= 3)
    out["r1_upset_auc_wide"] = auc(1 - p[r1w], GAMES.upset.to_numpy()[r1w])
    # Top-k precision: each year, the k most likely first-round upsets; share that happened.
    hits, n = 0, 0
    for y in years:
        idx = np.where(r1 & (YEARS == y))[0]
        top = idx[np.argsort(p[idx])[:k]]
        hits += GAMES.upset.to_numpy()[top].sum()
        n += len(top)
    out[f"top{k}_upset_hits"] = hits / len(years)
    per_year = pd.Series(ll, index=YEARS[m]).groupby(level=0).mean()
    return out, per_year


def compare(base_cols, cand_cols, years=DEV_YEARS, l2=1.0):
    """Paired comparison of two feature sets: mean delta log loss, its year-level standard error, wins."""
    pb, pc = cv_predict(base_cols, years, l2), cv_predict(cand_cols, years, l2)
    mb, yb = metrics(pb, years)
    mc, yc = metrics(pc, years)
    d = yc - yb
    return {"d_log_loss": mc["log_loss"] - mb["log_loss"], "se": d.std(ddof=1) / np.sqrt(len(d)), "years_better": int((d < 0).sum()),
            "d_auc": mc["r1_upset_auc"] - mb["r1_upset_auc"], "d_top8": mc["top8_upset_hits"] - mb["top8_upset_hits"]}, mc
