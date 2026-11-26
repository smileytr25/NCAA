import numpy as np, pandas as pd
from lib import *
pd.set_option("display.width", 200)

def coverage_years(col):
    ok = FEATURES[col].notna().groupby(YEARS).mean()
    return [y for y in DEV_YEARS if ok.get(y, 0) > 0.95]

print("== Base rating systems (LOYO on years each exists; paired vs margin on the same years)")
rows = []
for name, cols in {"seed gap only": ["seed"], "KenPom": ["kenpom_margin"], "Torvik": ["torvik_margin"], "avg margin (current)": ["margin"],
                   "avg no pace": ["margin_nopace"], "KenPom+Torvik sep": ["kenpom_margin", "torvik_margin"],
                   "barthag": ["barthag"], "elo": ["elo"], "TeamRankings": ["tr_rating"], "EvanMiya": ["em_rating"], "RPPF": ["rppf"],
                   "538": ["five38"], "Z rating": ["z_rating"], "margin+EvanMiya": ["margin", "em_rating"], "margin+TR": ["margin", "tr_rating"],
                   "margin+elo": ["margin", "elo"], "margin+538": ["margin", "five38"], "margin+RPPF": ["margin", "rppf"],
                   "margin+seed": ["margin", "seed"]}.items():
    yrs = sorted(set.intersection(*[set(coverage_years(c)) for c in cols]))
    c, m = compare(["margin"], cols, yrs)
    rows.append({"model": name, "years": f"{min(yrs)}-{max(yrs)} ({len(yrs)})", "log_loss": m["log_loss"], "vs_margin": c["d_log_loss"], "se": c["se"],
                 "r1_auc": m["r1_upset_auc"], "r1_auc_wide": m["r1_upset_auc_wide"], "top8_hits": m["top8_upset_hits"]})
print(pd.DataFrame(rows).round(4).to_string(index=False))

print("\n== Univariate screen: margin + one candidate (paired, years where candidate exists)")
rows = []
skip = {"margin", "kem", "bem", "kenpom_margin", "torvik_margin", "margin_nopace"}
for col in FEATURES.columns:
    if col in skip: continue
    yrs = coverage_years(col)
    if len(yrs) < 5: continue
    c, m = compare(["margin"], ["margin", col], yrs)
    rows.append({"feature": col, "n_years": len(yrs), "d_ll": c["d_log_loss"], "se": c["se"], "t": c["d_log_loss"] / c["se"] if c["se"] else 0,
                 "yrs_better": f'{c["years_better"]}/{len(yrs)}', "d_auc": c["d_auc"], "d_top8": c["d_top8"]})
df = pd.DataFrame(rows).sort_values("d_ll")
print(df.round(4).to_string(index=False))
