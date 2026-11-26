import numpy as np, pandas as pd, warnings, collections
warnings.filterwarnings("ignore")
from exp5_strategy import G, coef, matrix, YEARS_ALL, bracket_order, actual_winners, best_bracket, score
pd.set_option("display.width", 220)
mcols = [0, 1]
pick_lines, hit_lines, rows = collections.Counter(), collections.Counter(), []
for year in YEARS_ALL:
    if bracket_order(G, year) is None: continue
    order, P, seeds = matrix(year, mcols, coef(mcols, year))
    W = actual_winners(G, year)
    exp_r1 = sum((P[i, i ^ 1] if seeds[i] > seeds[i ^ 1] else 0) for i in range(64))
    q = int(round(exp_r1))
    picks, _ = best_bracket(P, seeds, q)
    for pos in picks[1].values():
        if seeds[pos] > seeds[pos ^ 1]:
            key = f"{int(seeds[pos^1])}-{int(seeds[pos])}"; pick_lines[key] += 1; hit_lines[key] += order[pos] in W[1]
    later = {l: sum(1 for s, pos in picks[l].items() if seeds[pos] > min(seeds[picks[l-1][2*s]], seeds[picks[l-1][2*s+1]])) for l in (2, 3, 4)}
    s = score(picks, order, W)
    base, _ = best_bracket(P, seeds, 0)
    sb = score(base, order, W)
    for joint in (q + 4,):
        pj, _ = best_bracket(P, seeds, joint, upset_levels=(1, 2))
        sj = score(pj, order, W)
    rows.append({"year": year, "quota": q, "pts_calibrated": s["points"], "pts_chalk": sb["points"], "pts_r1r2_quota": sj["points"],
                 "r1_correct_cal": s["correct"][1], "r1_correct_chalk": sb["correct"][1], "r2_upsets_picked": later[2], "s16_upsets": later[3], "e8_upsets": later[4]})
df = pd.DataFrame(rows)
print(df.to_string(index=False))
print("\nmeans:", df.mean(numeric_only=True).round(2).to_dict())
d = df.pts_calibrated - df.pts_chalk
print(f"calibrated vs chalk: mean {d.mean():+.1f} pts/yr, better {(d>0).sum()} / worse {(d<0).sum()} / same {(d==0).sum()}")
d2 = df.pts_r1r2_quota - df.pts_calibrated
print(f"R1+R2 joint quota vs R1 quota: mean {d2.mean():+.1f} pts/yr, better {(d2>0).sum()} / worse {(d2<0).sum()}")
hist = G[(G["round"] == 64) & (G.gap > 0)].groupby(["a_seed", "b_seed"]).upset.agg(["sum", "count"])
yrs = df.year.nunique()
print("\nR1 upsets by seed line: picked per year (hit rate) vs actual per year")
for (fa, fb), r in hist.iterrows():
    k = f"{int(fa)}-{int(fb)}"
    if r["count"] < 30: continue
    print(f"  {k:6s} picked {pick_lines[k]/yrs:4.2f}/yr (hit {hit_lines[k]/max(1,pick_lines[k]):.0%})   actual {r['sum']/G.year.nunique():4.2f}/yr")
