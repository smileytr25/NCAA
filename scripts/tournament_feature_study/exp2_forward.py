import numpy as np, pandas as pd, collections, time
from lib import *
# Candidate pool: everything except near-duplicate base ratings and features absent before 2016.
POOL = [c for c in FEATURES.columns if c not in {"kem", "bem", "margin_nopace", "kenpom_margin", "torvik_margin", "five38", "z_rating", "npb", "margin", "kem_change", "pre_gap"}]

def score(cols, years):
    p = cv_predict(cols, years)
    m = np.isin(YEARS, years)
    return log_loss(p[m], Y[m]).mean()

def forward(years, start=("margin",), tol=0.0005, max_steps=8, verbose=False):
    chosen, best = list(start), score(start, years)
    path = [(tuple(chosen), best)]
    for _ in range(max_steps):
        trials = {c: score(chosen + [c], years) for c in POOL if c not in chosen}
        c, s = min(trials.items(), key=lambda kv: kv[1])
        if best - s < tol:
            break
        chosen.append(c); best = s; path.append((tuple(chosen), s))
        if verbose: print(f"  + {c:20s} LOYO log loss {s:.4f}")
    return chosen, path

if __name__ == "__main__":
    t = time.time()
    print("== Forward selection on all dev years (2008-2022)")
    full, path = forward(DEV_YEARS, verbose=True)

    print("\n== Stability: forward selection on 40 random 11-of-14-year subsets")
    rng = np.random.default_rng(7)
    counts = collections.Counter(); sizes = []
    for i in range(40):
        yrs = sorted(rng.choice(DEV_YEARS, 11, replace=False))
        chosen, _ = forward(yrs)
        counts.update(chosen[1:]); sizes.append(len(chosen) - 1)
    print("mean features added:", np.mean(sizes))
    for c, n in counts.most_common(20):
        print(f"  {c:22s} {n/40:.0%}")
    print(f"({time.time()-t:.0f}s)")
