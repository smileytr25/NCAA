"""Play-style matchup interactions: does how A's offense fits B's defense (and vice versa) predict beyond the margin?
Each term is A's edge minus B's edge, so it is antisymmetric like every other feature."""
import numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from lib import *
FEATURES["ap_pre_sqrt"] = np.sqrt(GAMES.a_ap_pre_votes) - np.sqrt(GAMES.b_ap_pre_votes)
g = GAMES
z = lambda c: (c - c.mean()) / c.std()
def edge(off_a, def_b, off_b, def_a):
    return z(off_a) * z(def_b) - z(off_b) * z(def_a)
FEATURES["m_three"] = edge(g.a_three_rate, g.b_three_pctd, g.b_three_rate, g.a_three_pctd)       # 3-heavy offense vs leaky 3 defense
FEATURES["m_turnover"] = -edge(g.a_tov, g.b_tovd, g.b_tov, g.a_tovd)                              # sloppy offense vs ball-hawking defense
FEATURES["m_glass"] = edge(g.a_oreb, -g.b_dreb, g.b_oreb, -g.a_dreb)                              # offensive rebounding vs weak defensive glass
FEATURES["m_free_throws"] = edge(g.a_ftr, g.b_ftrd, g.b_ftr, g.a_ftrd)                            # gets to the line vs fouls a lot
FEATURES["m_rim"] = edge(g.a_close_share, g.b_rim_d, g.b_close_share, g.a_rim_d)                  # attacks the rim vs soft rim defense
FEATURES["m_size"] = (g.a_eff_hgt - g.b_eff_hgt) * np.abs(g.a_oreb - g.b_oreb) / 10                 # height edge, weighted by how much the glass matters
FEATURES["m_tempo_clash"] = (g.margin) * z(np.abs(g.a_kadj_t - g.b_kadj_t))                         # does a pace clash shrink the favorite's edge?
base = ["margin", "ap_pre_sqrt"]
def expanding(cols):
    p = np.full(len(Y), np.nan)
    for y in HOLDOUT_YEARS:
        pp, _ = forward_predict(cols, [y], [t for t in sorted(set(YEARS)) if t < y]); p[YEARS == y] = pp[YEARS == y]
    return p
allyrs = sorted(set(YEARS))
bd, bh, ba = metrics(cv_predict(base), DEV_YEARS)[0], metrics(expanding(base), HOLDOUT_YEARS)[0], metrics(cv_predict(base, allyrs), allyrs)[0]
rows = []
for c in [c for c in FEATURES.columns if c.startswith("m_")] + ["ALL matchups"]:
    cols = base + ([c] if c != "ALL matchups" else [k for k in FEATURES.columns if k.startswith("m_")])
    c_dev, y_dev = compare(base, cols, DEV_YEARS)
    h = metrics(expanding(cols), HOLDOUT_YEARS)[0]; a = metrics(cv_predict(cols, allyrs), allyrs)[0]
    rows.append({"matchup": c, "dev_d_ll": c_dev["d_log_loss"], "dev_t": c_dev["d_log_loss"] / c_dev["se"], "dev_yrs_better": f'{c_dev["years_better"]}/14',
                 "holdout_d_ll": h["log_loss"] - bh["log_loss"], "all18_d_ll": a["log_loss"] - ba["log_loss"], "d_r1_upset_auc": a["r1_upset_auc"] - ba["r1_upset_auc"]})
print("vs the shipped model (margin + preseason AP); negative log loss = better\n")
print(pd.DataFrame(rows).round(4).to_string(index=False))
