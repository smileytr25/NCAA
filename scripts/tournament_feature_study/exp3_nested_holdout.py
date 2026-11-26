import numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from lib import *
import exp2_forward as fw   # reuses POOL / forward (module-level code guarded below)
pd.set_option("display.width", 220)

# Log-transform AP votes too (votes are heavy-tailed: 0 for most of the field).
FEATURES["ap_pre_log"] = np.log1p(GAMES.a_ap_pre_votes) - np.log1p(GAMES.b_ap_pre_votes)
FEATURES["ap_pre_sqrt"] = np.sqrt(GAMES.a_ap_pre_votes) - np.sqrt(GAMES.b_ap_pre_votes)

SETS = {
    "A margin only": ["margin"],
    "B margin + school_hist (current idea)": ["margin", "school_hist"],
    "C margin + AP preseason": ["margin", "ap_pre_votes"],
    "C2 margin + AP preseason sqrt": ["margin", "ap_pre_sqrt"],
    "C3 margin + AP preseason log": ["margin", "ap_pre_log"],
    "D C + tovd + rim_d": ["margin", "ap_pre_votes", "tovd", "rim_d"],
    "E C + school_hist": ["margin", "ap_pre_votes", "school_hist"],
    "F C + tovd": ["margin", "ap_pre_votes", "tovd"],
    "G forward-8": ["margin", "ap_pre_votes", "tovd", "rim_d", "em_tempo", "wab", "r_score", "dog_exp", "ast"],
}

def expanding(cols, years=HOLDOUT_YEARS, l2=1.0):
    """Each holdout year predicted by a model trained on every earlier year (what production would do)."""
    p = np.full(len(Y), np.nan)
    for y in years:
        pp, _ = forward_predict(cols, [y], [t for t in sorted(set(YEARS)) if t < y], l2)
        p[YEARS == y] = pp[YEARS == y]
    return p

rows = []
base_dev, base_ho = None, None
for name, cols in SETS.items():
    pd_ = cv_predict(cols, DEV_YEARS); md, yd = metrics(pd_, DEV_YEARS)
    ph = expanding(cols); mh, yh = metrics(ph, HOLDOUT_YEARS)
    if base_dev is None: base_dev, base_ho = yd, yh
    rows.append({"set": name, "dev_ll": md["log_loss"], "dev_d": (yd - base_dev).mean(), "dev_better": f"{((yd-base_dev)<0).sum()}/14",
                 "dev_auc": md["r1_upset_auc"], "dev_top8": md["top8_upset_hits"],
                 "ho_ll": mh["log_loss"], "ho_d": (yh - base_ho).mean(), "ho_better": f"{((yh-base_ho)<0).sum()}/4",
                 "ho_acc": mh["accuracy"], "ho_auc": mh["r1_upset_auc"], "ho_top8": mh["top8_upset_hits"]})
print(pd.DataFrame(rows).round(4).to_string(index=False))

print("\n== Nested CV of the forward-selection PROCEDURE (selection redone inside every outer fold)")
p_nested = np.full(len(Y), np.nan); picked = []
for y in DEV_YEARS:
    inner = [t for t in DEV_YEARS if t != y]
    chosen, _ = fw.forward(inner, tol=0.0005)
    picked.append(chosen[1:])
    pp, _ = forward_predict(chosen, [y], inner)
    p_nested[YEARS == y] = pp[YEARS == y]
for tol in (0.0005,):
    m, yy = metrics(p_nested, DEV_YEARS)
    print(f"nested forward (tol {tol}): dev log loss {m['log_loss']:.4f} vs margin-only {metrics(cv_predict(['margin']), DEV_YEARS)[0]['log_loss']:.4f}")
import collections
print("features picked across outer folds:", collections.Counter(f for p in picked for f in p).most_common(8))
