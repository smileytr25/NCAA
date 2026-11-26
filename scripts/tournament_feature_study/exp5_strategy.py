import numpy as np, pandas as pd, warnings, time, json
warnings.filterwarnings("ignore")
from lib import GAMES, fit_logistic, sigmoid
from bracket import bracket_order, actual_winners, best_bracket, score, reach_probabilities, POINTS
pd.set_option("display.width", 220)

# Team table (one row per team-year in the field).
cols = ["no", "seed", "kem", "bem", "kadj_t", "ap_pre_votes"]
T = pd.concat([GAMES[["year"] + [f"{s}_{c}" for c in cols]].set_axis(["year"] + cols, axis=1) for s in "ab"]).drop_duplicates(["year", "no"]).set_index(["year", "no"])

def pair_features(a, b):
    pace = (a.kadj_t + b.kadj_t) / 200
    margin = ((a.kem - b.kem) + (a.bem - b.bem)) / 2 * pace
    ap = np.sqrt(a.ap_pre_votes) - np.sqrt(b.ap_pre_votes)
    return np.array([margin, ap])

G = GAMES
X_all = np.c_[G.margin, np.sqrt(G.a_ap_pre_votes) - np.sqrt(G.b_ap_pre_votes)]
MODELS = {"margin only": [0], "margin + AP preseason": [0, 1]}
YEARS_ALL = sorted(G.year.unique())

def coef(model_cols, exclude_year):
    tr = (G.year != exclude_year).to_numpy()
    X = X_all[:, model_cols]
    return fit_logistic(X[tr], G.a_won.to_numpy(float)[tr], l2=1e-3)

def matrix(year, model_cols, beta):
    order = bracket_order(G, year)
    rows = [T.loc[(year, t)] for t in order]
    n = len(order); P = np.full((n, n), 0.5)
    for i in range(n):
        for j in range(i + 1, n):
            p = sigmoid(pair_features(rows[i], rows[j])[model_cols] @ beta)
            P[i, j], P[j, i] = p, 1 - p
    return order, P, np.array([r.seed for r in rows])

def r1_info(picks, order, seeds, winners):
    upsets = hits = 0
    for slot, pos in picks[1].items():
        opp = pos ^ 1
        if seeds[pos] > seeds[opp]:
            upsets += 1; hits += order[pos] in winners[1]
    return upsets, hits

QUOTAS = [None, 0, 2, 4, 6, 8, 9, 10, 12]
t = time.time(); rows = []
for model, mcols in MODELS.items():
    for year in YEARS_ALL:
        order = bracket_order(G, year)
        if order is None: continue
        beta = coef(mcols, year)
        order, P, seeds = matrix(year, mcols, beta)
        winners = actual_winners(G, year)
        reach = reach_probabilities(P)
        r1_expected_upsets = sum((P[i, i ^ 1] if seeds[i] > seeds[i ^ 1] else 0) for i in range(64))
        for q in QUOTAS + ["calibrated"]:
            quota = int(round(r1_expected_upsets)) if q == "calibrated" else q
            picks, value = best_bracket(P, seeds, quota)
            check = sum(POINTS[l - 1] * reach[l][pos] for l in picks for pos in picks[l].values())
            assert abs(check - value) < 1e-6, (check, value)
            s = score(picks, order, winners)
            up, hit = r1_info(picks, order, seeds, winners)
            champ = picks[6][0]
            rows.append({"model": model, "year": year, "strategy": "max-EV (no quota)" if q is None else (f"calibrated quota" if q == "calibrated" else f"R1 quota {q}"),
                         "quota": quota, "expected_pts": value, "points": s["points"], "correct": sum(s["correct"].values()), "r1_correct": s["correct"][1],
                         "r2_correct": s["correct"][2], "r1_upsets_picked": up, "r1_upset_hits": hit, "champion": order[champ] in winners[6],
                         "actual_r1_upsets": int(G[(G.year == year) & (G["round"] == 64)].upset.sum()), "model_expected_r1_upsets": r1_expected_upsets})
df = pd.DataFrame(rows)
print(f"({time.time()-t:.0f}s, {df.year.nunique()} tournaments)")
agg = df.groupby(["model", "strategy"], sort=False).agg(expected_pts=("expected_pts", "mean"), points=("points", "mean"), correct=("correct", "mean"),
      r1_correct=("r1_correct", "mean"), r2_correct=("r2_correct", "mean"), r1_upsets=("r1_upsets_picked", "mean"), r1_upset_hits=("r1_upset_hits", "mean"),
      champs=("champion", "sum")).round(2)
agg["upset_precision"] = (agg.r1_upset_hits / agg.r1_upsets).round(3)
print(agg.to_string())
print("\nactual R1 upsets/yr:", df.groupby("year").actual_r1_upsets.first().mean().round(2),
      " model-expected R1 upsets/yr:", df[df.model == "margin + AP preseason"].groupby("year").model_expected_r1_upsets.first().mean().round(2))
