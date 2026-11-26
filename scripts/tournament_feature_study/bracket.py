"""Bracket engine for the study: exact advancement probabilities and the max-expected-points bracket
subject to a quota of first-round upsets (exact DP over the bracket tree)."""
import numpy as np

POINTS = [10, 20, 40, 80, 160, 320]
NEG = -1e18
_SUMS = {}


class _Sums(dict):
    def __missing__(self, K):
        i = np.arange(K + 1)
        self[K] = (i[:, None] + i[None, :]).ravel()
        return self[K]


SUMS = _Sums()


def bracket_order(games, year):
    """The year's 64 teams in bracket order (adjacent pairs meet in round 1, adjacent fours in round 2, ...)."""
    season = games[games.year == year]
    by_round = {r: season[season["round"] == r] for r in (64, 32, 16, 8, 4, 2)}
    if len(by_round[64]) != 32:
        return None

    def game_with(team, rnd):
        g = by_round[rnd]
        return g[(g.a_no == team) | (g.b_no == team)].iloc[0]

    def leaves(row, rnd):
        if rnd == 64:
            return [row.a_no, row.b_no]
        prev = rnd * 2
        return leaves(game_with(row.a_no, prev), prev) + leaves(game_with(row.b_no, prev), prev)
    return leaves(by_round[2].iloc[0], 2)


def actual_winners(games, year):
    season = games[games.year == year]
    return {lvl: set(np.where(season[season["round"] == r].a_won == 1, season[season["round"] == r].a_no, season[season["round"] == r].b_no))
            for lvl, r in enumerate((64, 32, 16, 8, 4, 2), 1)}


def reach_probabilities(P):
    """reach[l][i]: chance team i (bracket position) wins its level-l game slot. P[i, j] = P(i beats j)."""
    n = P.shape[0]
    reach = [np.ones(n)]
    for level in range(1, 7):
        size = 2 ** level
        r = np.zeros(n)
        for i in range(n):
            start = (i // size) * size
            half = size // 2
            other = range(start + half, start + size) if (i - start) < half else range(start, start + half)
            r[i] = reach[-1][i] * sum(reach[-1][j] * P[i, j] for j in other)
        reach.append(r)
    return reach


def best_bracket(P, seeds, quota=None, upset_levels=(1,), lam_deep=0.0, lam_cinderella=0.0):
    """Max expected points bracket. With `quota`, exactly that many upsets (by seed) in `upset_levels`.

    Returns picks[level] = list of winning positions per slot, and the expected points.
    """
    n = P.shape[0]
    reach = reach_probabilities(P)
    K = 64 if quota is None else quota
    # V[level][i] = array over k of best value of block (level, containing i) given i wins it with k upsets inside.
    # Level 0: each team "wins" its own leaf with 0 upsets.
    V = [{i: np.r_[0.0, np.full(K, NEG)] for i in range(n)}]
    choice = [{}]
    for level in range(1, 7):
        size, half = 2 ** level, 2 ** (level - 1)
        Vl, ch = {}, {}
        count = quota is not None and level in upset_levels
        for i in range(n):
            start = (i // size) * size
            own_first = (i - start) < half
            other = list(range(start + half, start + size)) if own_first else list(range(start, start + half))
            best = np.full(K + 1, NEG); arg = [None] * (K + 1)
            for u in other:
                upset = 1 if (count and seeds[i] > seeds[u]) else 0
                a, b = V[-1][i], V[-1][u]
                M = (a[:, None] + b[None, :]).ravel()
                if level == 1 and lam_deep and seeds[i] >= 11 and seeds[u] <= 6:
                    M = M + lam_deep          # a double-digit seed over a 1-6 seed
                ks = SUMS[K] + upset
                ok = (ks <= K) & (M > NEG / 2)
                if not ok.any():
                    continue
                cand = np.full(K + 1, NEG)
                np.maximum.at(cand, ks[ok], M[ok])
                better = cand > best
                for k in np.nonzero(better)[0]:
                    flat = np.nonzero(ok & (ks == k) & (M == cand[k]))[0][0]
                    arg[k] = (u, flat // (K + 1), flat % (K + 1))
                best = np.maximum(best, cand)
            add = POINTS[level - 1] * reach[level][i] + (lam_cinderella if level == 2 and seeds[i] >= 10 else 0.0)
            Vl[i] = np.where(best > NEG / 2, best + add, NEG)
            ch[i] = arg
        V.append(Vl); choice.append(ch)
    # Root: best champion with exactly the quota (or any k without one).
    if quota is None:
        champ, k = max(((i, int(np.argmax(V[6][i]))) for i in range(n)), key=lambda t: V[6][t[0]][t[1]])
    else:
        champ = max(range(n), key=lambda i: V[6][i][K])
        k = K
        if V[6][champ][K] < NEG / 2:
            return None, None
    value = V[6][champ][k]
    picks = {level: {} for level in range(1, 7)}

    def walk(level, i, k):
        if level == 0:
            return
        size = 2 ** level
        picks[level][i // size] = i
        u, k1, k2 = choice[level][i][k]
        walk(level - 1, i, k1)
        walk(level - 1, u, k2)
    walk(6, champ, k)
    return picks, value


def score(picks, order, winners):
    out = {"points": 0, "correct": {l: 0 for l in range(1, 7)}}
    for level, slots in picks.items():
        for _, pos in slots.items():
            if order[pos] in winners[level]:
                out["correct"][level] += 1
                out["points"] += POINTS[level - 1]
    return out
