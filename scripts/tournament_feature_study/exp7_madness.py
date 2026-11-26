"""Do realistic upset mixes cost points? Targets from the model's own expectations:
R1 total upsets, R1 'deep' upsets (11+ seed over a 1-6 seed), and double-digit seeds in the Sweet 16."""
import io, contextlib, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
with contextlib.redirect_stdout(io.StringIO()):
    from exp5_strategy import G, coef, matrix, YEARS_ALL, bracket_order, actual_winners, best_bracket, score, reach_probabilities, POINTS
pd.set_option("display.width", 220)

def counts(picks, seeds):
    deep = sum(1 for pos in picks[1].values() if seeds[pos] >= 11 and seeds[pos ^ 1] <= 6)
    r1 = sum(1 for pos in picks[1].values() if seeds[pos] > seeds[pos ^ 1])
    cind = sum(1 for pos in picks[2].values() if seeds[pos] >= 10)
    return r1, deep, cind

def true_ev(picks, reach):
    return sum(POINTS[l - 1] * reach[l][pos] for l in picks for pos in picks[l].values())

def solve(P, seeds, quota, deep_target=None, cind_target=None):
    lam = {"d": 0.0, "c": 0.0}
    run = lambda: best_bracket(P, seeds, quota, lam_deep=lam["d"], lam_cinderella=lam["c"])[0]
    def bisect(key, target, idx):
        lo, hi = 0.0, 400.0
        if counts(run(), seeds)[idx] >= target:
            return
        for _ in range(14):
            lam[key] = (lo + hi) / 2
            if counts(run(), seeds)[idx] >= target: hi = lam[key]
            else: lo = lam[key]
        lam[key] = hi
    for _ in range(2):
        if deep_target is not None: lam["d"] = 0.0; bisect("d", deep_target, 1)
        if cind_target is not None: lam["c"] = 0.0; bisect("c", cind_target, 2)
    return run()

rows = []
for year in YEARS_ALL:
    if bracket_order(G, year) is None: continue
    order, P, seeds = matrix(year, [0, 1], coef([0, 1], year))
    W = actual_winners(G, year); reach = reach_probabilities(P)
    exp_r1 = sum(P[i, i ^ 1] for i in range(64) if seeds[i] > seeds[i ^ 1])
    exp_deep = sum(P[i, i ^ 1] for i in range(64) if seeds[i] >= 11 and seeds[i ^ 1] <= 6)
    exp_cind = sum(reach[2][i] for i in range(64) if seeds[i] >= 10)
    q, D, C = int(round(exp_r1)), int(round(exp_deep)), int(round(exp_cind))
    real_deep = sum(1 for g in G[(G.year == year) & (G["round"] == 64)].itertuples() if g.upset and g.b_seed >= 11 and g.a_seed <= 6)
    real_cind = sum(1 for t in W[2] if seeds[order.index(t)] >= 10)
    for name, kw in {"shipped (R1 count only)": {}, "+ deep-upset count": {"deep_target": D},
                     "+ Sweet 16 Cinderella count": {"cind_target": C}, "+ both": {"deep_target": D, "cind_target": C},
                     "+ 1 Cinderella": {"cind_target": 1},
                     "+ deep + 1 Cinderella": {"deep_target": D, "cind_target": 1}}.items():
        picks = solve(P, seeds, q, **kw)
        s = score(picks, order, W); r1, deep, cind = counts(picks, seeds)
        deep_hits = sum(1 for pos in picks[1].values() if seeds[pos] >= 11 and seeds[pos ^ 1] <= 6 and order[pos] in W[1])
        cind_hits = sum(1 for pos in picks[2].values() if seeds[pos] >= 10 and order[pos] in W[2])
        rows.append({"strategy": name, "year": year, "ev": true_ev(picks, reach), "points": s["points"], "correct": sum(s["correct"].values()),
                     "r1": s["correct"][1], "s16_right": s["correct"][2], "r1_upsets": r1, "deep_picked": deep, "deep_hits": deep_hits,
                     "cind_picked": cind, "cind_hits": cind_hits, "champ": order[picks[6][0]] in W[6],
                     "exp_deep": exp_deep, "exp_cind": exp_cind, "real_deep": real_deep, "real_cind": real_cind})
df = pd.DataFrame(rows)
a = df.groupby("strategy", sort=False).agg(ev=("ev", "mean"), points=("points", "mean"), correct=("correct", "mean"), r1=("r1", "mean"),
    s16_right=("s16_right", "mean"), r1_upsets=("r1_upsets", "mean"), deep=("deep_picked", "mean"), deep_hits=("deep_hits", "sum"),
    deep_picked=("deep_picked", "sum"), cind=("cind_picked", "mean"), cind_hits=("cind_hits", "sum"), cind_picked=("cind_picked", "sum"), champs=("champ", "sum"))
a["deep_hit%"] = (a.deep_hits / a.deep_picked).round(2); a["cind_hit%"] = (a.cind_hits / a.cind_picked).round(2)
print(a.drop(columns=["deep_hits", "deep_picked", "cind_hits", "cind_picked"]).round(2).to_string())
y = df[df.strategy == "shipped (R1 count only)"]
print(f"\nper year: model expects {y.exp_deep.mean():.2f} deep R1 upsets (real {y.real_deep.mean():.2f}) and {y.exp_cind.mean():.2f} double-digit Sweet 16 teams (real {y.real_cind.mean():.2f}); "
      f"years with >=1 real Cinderella: {(y.real_cind > 0).sum()}/{len(y)}")
base = df[df.strategy == "shipped (R1 count only)"].set_index("year").points
for name in df.strategy.unique()[1:]:
    d = df[df.strategy == name].set_index("year").points - base
    print(f"  {name:32s} vs shipped: {d.mean():+6.1f} pts/yr (se {d.std(ddof=1)/np.sqrt(len(d)):.1f})  better {(d>0).sum()}, worse {(d<0).sum()}, same {(d==0).sum()}")
