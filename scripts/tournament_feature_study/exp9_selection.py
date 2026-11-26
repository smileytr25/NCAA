"""At-large selection model: who among non-champions gets an at-large bid, from pre-Selection-Sunday resume and quality.
Every D1 team 2013-2026: Torvik ratings (cbb datasets); tournament teams' WAB taken pre-tournament (KenPom Barttorvik
file) because the all-team files count postseason games. Labels from Resumes.csv bid types."""
import numpy as np, pandas as pd, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
CBB = Path.home() / ".cache/kagglehub/datasets/andrewsundberg/college-basketball-dataset/versions/11"
MM = Path.home() / ".cache/kagglehub/datasets/nishaanamin/march-madness-data/versions/167"
POWER = {"B10", "SEC", "B12", "ACC", "BE", "P12"}

def load():
    frames = [pd.read_csv(CBB / "cbb.csv")]
    for y in (2026,):
        f = pd.read_csv(CBB / f"cbb{str(y)[2:]}.csv"); f["YEAR"] = y; frames.append(f)
    d = pd.concat(frames, ignore_index=True)
    d = d[d.YEAR != 2020]
    kb = pd.read_csv(MM / "KenPom Barttorvik.csv")[["YEAR", "TEAM", "WAB", "W", "L"]].rename(columns={"WAB": "WAB_PRE", "W": "W_PRE", "L": "L_PRE"})
    bids = pd.read_csv(MM / "Resumes.csv")[["YEAR", "TEAM", "BID TYPE"]]
    d = d.merge(kb, on=["YEAR", "TEAM"], how="left").merge(bids, on=["YEAR", "TEAM"], how="left")
    d["in_field"] = d["BID TYPE"].notna()
    d["auto"] = d["BID TYPE"] == "Auto"
    d["at_large"] = d["BID TYPE"] == "At-Large"
    d["wab"] = np.where(d.WAB_PRE.notna(), d.WAB_PRE, d.WAB)
    d["em"] = d.ADJOE - d.ADJDE
    d["em_rank"] = d.groupby("YEAR").em.rank(ascending=False)
    d["power"] = d.CONF.isin(POWER).astype(float)
    return d

def sigmoid(x): return 1 / (1 + np.exp(-x))
def fit(X, y, l2=1e-3):
    X = np.c_[np.ones(len(X)), X]; b = np.zeros(X.shape[1])
    for _ in range(60):
        p = sigmoid(X @ b); w = p * (1 - p) + 1e-9
        step = np.linalg.solve((X.T * w) @ X + l2 * np.eye(len(b)), X.T @ (y - p) - l2 * b); b += step
        if abs(step).max() < 1e-10: break
    return b

if __name__ == "__main__":
    d = load()
    unmatched = d[(d.YEAR >= 2013)].groupby("YEAR").apply(lambda g: g.in_field.sum())
    print("field teams matched per year:", unmatched.to_dict())
    cand = d[~d.auto].copy()
    feats = {"WAB": ["wab"], "quality rank": ["log_rank"], "WAB + quality": ["wab", "log_rank"], "WAB + quality + power": ["wab", "log_rank", "power"]}
    cand["log_rank"] = np.log(cand.em_rank)
    for name, cols in feats.items():
        ll, hits, slots = [], 0, 0
        for y in sorted(cand.YEAR.unique()):
            tr, te = cand[cand.YEAR != y], cand[cand.YEAR == y]
            b = fit(tr[cols].to_numpy(float), tr.at_large.to_numpy(float))
            p = sigmoid(np.c_[np.ones(len(te)), te[cols].to_numpy(float)] @ b)
            yv = te.at_large.to_numpy(float)
            ll.append(-np.mean(yv * np.log(np.clip(p, 1e-6, 1)) + (1 - yv) * np.log(np.clip(1 - p, 1e-6, 1))))
            k = int(yv.sum()); top = np.argsort(-p)[:k]; hits += yv[top].sum(); slots += k
        print(f"{name:26s} LOYO log loss {np.mean(ll):.4f}   top-K picks right {hits:.0f}/{slots} ({hits/slots:.1%})")
    b = fit(cand[["wab", "log_rank"]].to_numpy(float), cand.at_large.to_numpy(float))
    print("final WAB + quality coefficients (intercept, wab, log rank):", b.round(3))
    edge = cand[(cand.wab > -3) & (cand.wab < 3)]
    print(edge.groupby(pd.cut(edge.wab, [-3, -2, -1, 0, 1, 2, 3])).at_large.agg(["mean", "size"]).round(2).T)
