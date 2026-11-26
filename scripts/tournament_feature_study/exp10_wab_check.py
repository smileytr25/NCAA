"""Does a WAB computed from the site's game results and a ratings table match Torvik's? (2025-26, through Selection Sunday.)"""
import re, sqlite3, numpy as np, pandas as pd
from exp9_selection import load, sigmoid
from build_data import LOCAL_TO_KAGGLE, REPO
d = load(); t = d[d.YEAR == 2026].set_index("TEAM")
con = sqlite3.connect(REPO / ".local/ncaa.sqlite")
games = pd.read_sql("SELECT date, home_team, away_team, home_points, away_points FROM games WHERE season='2025-26' AND date<='2026-03-15' AND home_points IS NOT NULL", con)
names = set(games.home_team) | set(games.away_team)
def to_cbb(n):
    bare = re.sub(r" \(.*\)$", "", n)
    for c in (n, LOCAL_TO_KAGGLE.get(n, ""), bare, bare.replace(" State", " St."), n.replace(" State", " St."), bare.replace("Saint ", "St. ")):
        if c in t.index: return c
m = {n: to_cbb(n) for n in names}
print("site teams matched to Torvik:", sum(v is not None for v in m.values()), "of", len(names))
games = games[games.home_team.map(m).notna() & games.away_team.map(m).notna()]
em, tempo = t.em, t.ADJ_T
rank_em = em.sort_values(ascending=False)
for bubble_rank in (35, 45, 55):
    for hca in (3.2,):
        b_em = rank_em.iloc[bubble_rank - 5:bubble_rank + 5].mean(); b_t = tempo.mean()
        wab = {}
        for g in games.itertuples():
            for team, opp, sign, won in ((g.home_team, g.away_team, 1, g.home_points > g.away_points), (g.away_team, g.home_team, -1, g.away_points > g.home_points)):
                o = m[opp]
                p_bubble = sigmoid(0.1628 * ((b_em - em[o]) * (b_t + tempo[o]) / 200 + sign * hca))
                wab[m[team]] = wab.get(m[team], 0) + won - p_bubble
        mine = pd.Series(wab); theirs = t.wab.reindex(mine.index)
        ok = theirs.notna()
        slope = np.polyfit(theirs[ok], mine[ok], 1)
        near = ok & (theirs.abs() < 6)
        print(f"bubble = rank {bubble_rank}: corr {np.corrcoef(mine[ok], theirs[ok])[0,1]:.3f}, mine = {slope[0]:.2f} x Torvik {slope[1]:+.2f}, "
              f"mean abs diff near bubble {np.abs(mine[near] - theirs[near]).mean():.2f}")
