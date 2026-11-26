import pandas as pd, numpy as np, warnings
warnings.filterwarnings("ignore")
from lib import GAMES, DIFF
# One row per team-year in the field (from games), with tournament wins.
rows = []
for s in "ab":
    t = GAMES[["year", f"{s}_no"] + [f"{s}_{c}" for c in DIFF]].copy()
    t.columns = ["year", "no"] + DIFF
    rows.append(t)
teams = pd.concat(rows).drop_duplicates(["year", "no"])
wins = pd.concat([GAMES.loc[GAMES.a_won == 1, ["year", "a_no"]].rename(columns={"a_no": "no"}),
                  GAMES.loc[GAMES.a_won == 0, ["year", "b_no"]].rename(columns={"b_no": "no"})]).groupby(["year", "no"]).size()
teams["wins"] = [wins.get((y, n), 0) for y, n in zip(teams.year, teams.no)]

def partial(g, c):
    d = g[["kem", c, "wins"]].dropna()
    if len(d) < 30 or d[c].std() == 0: return np.nan
    X = np.c_[np.ones(len(d)), d.kem]
    r = lambda v: v - X @ np.linalg.lstsq(X, v, rcond=None)[0]
    return np.corrcoef(r(d[c].to_numpy(float)), r(d.wins.to_numpy(float)))[0, 1]

out = []
for c in DIFF:
    if c == "kem": continue
    by = {y: partial(g, c) for y, g in teams.groupby("year")}
    old = [v for y, v in by.items() if y <= 2024 and not np.isnan(v)]
    out.append({"feature": c, "partial_r_2008_24": np.mean(old) if old else np.nan, "sd_years": np.std(old) if old else np.nan,
                "r_2025": by.get(2025), "r_2026": by.get(2026)})
df = pd.DataFrame(out).sort_values("partial_r_2008_24", key=abs, ascending=False)
print(df.round(3).to_string(index=False))
