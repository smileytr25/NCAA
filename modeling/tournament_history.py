"""Historical NCAA tournament data: inspect it, calibrate the game model, and
derive the upset thresholds the bracket projection uses.

    pip install kagglehub          # only this script needs it
    python -m modeling.tournament_history            # report only
    python -m modeling.tournament_history --write    # also rewrite modeling/tournament_calibration.json

Data: https://www.kaggle.com/datasets/nishaanamin/march-madness-data
(every tournament game 2008-2025 with seeds and scores, plus each team's
pre-tournament KenPom and Barttorvik ratings) and
https://www.kaggle.com/datasets/jonathanpilafas/2024-march-madness-statistical-analysis
(KenPom summaries and tournament results back to 2002).

What it produces
----------------
1. A win-probability model. A game's expected margin comes from pre-tournament
   adjusted efficiency (KenPom and Barttorvik agree closely, so they are
   averaged); the margin becomes a probability on a logistic curve whose slope
   is fit to the games. Seed adds nothing once ratings are known, so it is not
   part of the probability.
2. Upset thresholds per seed pairing. Each pairing has a historical upset rate
   (smoothed across seed gaps, because 68 games per pairing is a small sample).
   The threshold is the win probability the underdog must reach to be picked:
   the quantile of historical underdog probabilities that leaves exactly the
   historical share of games above it. Picking every game that clears its
   threshold reproduces the historical upset rate and picks the games most
   likely to be the upsets.
3. A backtest that replays each tournament through the same pick procedure the
   projection uses.
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

DATASET = "nishaanamin/march-madness-data"
CALIBRATION_PATH = Path(__file__).with_name("tournament_calibration.json")
ROUNDS = (64, 32, 16, 8, 4, 2)                   # teams left when the round starts
SHRINKAGE = 12          # pseudo-games of the gap-level rate blended into each pairing
ROUND_NAMES = {64: "First round", 32: "Second round", 16: "Sweet 16", 8: "Elite Eight", 4: "Final Four", 2: "Championship"}
BRACKET_ORDER = (1, 8, 5, 4, 6, 3, 7, 2)         # mirrors utility.bracket_projection


def download():
    import kagglehub
    return Path(kagglehub.dataset_download(DATASET))


# --- Loading ---------------------------------------------------------------

def load_games(path):
    """One row per tournament game, with both teams' pre-tournament ratings."""
    matchups = pd.read_csv(path / "Tournament Matchups.csv")
    matchups = matchups[matchups["SCORE"].notna()].copy()
    ratings = pd.read_csv(path / "KenPom Barttorvik.csv")[["YEAR", "TEAM NO", "KADJ EM", "KADJ T", "BADJ EM", "BADJ T"]]
    rows = []
    for year, group in matchups.groupby("YEAR"):
        group = group.sort_values("BY YEAR NO", ascending=False).reset_index(drop=True)
        for i in range(0, len(group) - 1, 2):
            a, b = group.iloc[i], group.iloc[i + 1]
            if a["CURRENT ROUND"] != b["CURRENT ROUND"]:
                raise ValueError(f"{year}: rows {i} and {i + 1} are not one game")
            rows.append({"year": int(year), "round": int(a["CURRENT ROUND"]),
                         "a_no": int(a["TEAM NO"]), "a": a["TEAM"], "a_seed": int(a["SEED"]), "a_score": float(a["SCORE"]),
                         "b_no": int(b["TEAM NO"]), "b": b["TEAM"], "b_seed": int(b["SEED"]), "b_score": float(b["SCORE"])})
    games = pd.DataFrame(rows)
    for side in "ab":
        games = games.merge(
            ratings.rename(columns={"YEAR": "year", "TEAM NO": f"{side}_no", "KADJ EM": f"{side}_kem", "KADJ T": f"{side}_kt",
                                    "BADJ EM": f"{side}_bem", "BADJ T": f"{side}_bt"}),
            on=["year", f"{side}_no"], how="left")
    games = games.dropna(subset=["a_kem", "b_kem"]).reset_index(drop=True)
    pace = (games.a_kt + games.b_kt) / 2 / 100
    games["kenpom_margin"] = (games.a_kem - games.b_kem) * pace
    games["torvik_margin"] = (games.a_bem - games.b_bem) * pace
    games["margin"] = (games.kenpom_margin + games.torvik_margin) / 2
    games["a_won"] = (games.a_score > games.b_score).astype(float)
    return orient(games)


def orient(games):
    """Express every game from the better seed's side (A = favorite). Equal seeds stay as listed."""
    swap = games.a_seed > games.b_seed
    out = games.copy()
    for column in ("no", "", "seed", "score", "kem", "kt", "bem", "bt"):
        a = f"a_{column}" if column else "a"
        b = f"b_{column}" if column else "b"
        out.loc[swap, [a, b]] = games.loc[swap, [b, a]].to_numpy()
    for column in ("kenpom_margin", "torvik_margin", "margin"):
        out.loc[swap, column] = -games.loc[swap, column]
    out["a_won"] = (out.a_score > out.b_score).astype(float)
    out["gap"] = out.b_seed - out.a_seed
    out["upset"] = ((out.gap > 0) & (out.a_won == 0)).astype(int)
    return out


# --- Win probability -------------------------------------------------------

def sigmoid(x):
    return 1 / (1 + np.exp(-x))


def log_loss(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def fit_logistic(X, y, l2=1e-6, iterations=60):
    X = np.asarray(X, dtype=float)
    if X.ndim == 1:
        X = X[:, None]
    beta = np.zeros(X.shape[1])
    for _ in range(iterations):
        p = sigmoid(X @ beta)
        weight = p * (1 - p) + 1e-9
        step = np.linalg.solve((X.T * weight) @ X + l2 * np.eye(len(beta)), X.T @ (y - p) - l2 * beta)
        beta += step
        if np.abs(step).max() < 1e-10:
            break
    return beta


def compare_models(games):
    """Leave-one-year-out log loss for each candidate predictor."""
    gap = games.gap.to_numpy(float)
    candidates = {
        "seed gap only": np.c_[gap],
        "KenPom margin": np.c_[games.kenpom_margin],
        "Barttorvik margin": np.c_[games.torvik_margin],
        "KenPom + Barttorvik": np.c_[games.kenpom_margin, games.torvik_margin],
        "ratings average": np.c_[games.margin],
        "ratings average + seed gap": np.c_[games.margin, gap],
    }
    y = games.a_won.to_numpy()
    result = {}
    for name, X in candidates.items():
        total, count = 0.0, 0
        for year in games.year.unique():
            train, test = (games.year != year).to_numpy(), (games.year == year).to_numpy()
            beta = fit_logistic(X[train], y[train])
            total += log_loss(sigmoid(X[test] @ beta), y[test]) * test.sum()
            count += test.sum()
        result[name] = round(total / count, 4)
    return result


def calibration_table(games, slope):
    p = sigmoid(slope * games.margin)
    frame = pd.DataFrame({"p": p, "y": games.a_won})
    frame["bin"] = pd.cut(frame.p, [0, .2, .3, .4, .5, .6, .7, .8, .9, 1.0])
    return frame.groupby("bin", observed=True).agg(games=("y", "size"), predicted=("p", "mean"), actual=("y", "mean")).round(3)


# --- Upset rates and thresholds -------------------------------------------

def isotonic_decreasing(values, weights):
    """Pool-adjacent-violators: the closest non-increasing sequence to `values`."""
    blocks = []                                    # [mean, weight, count]
    for value, weight in zip(values, weights):
        blocks.append([float(value), float(weight), 1])
        while len(blocks) > 1 and blocks[-2][0] < blocks[-1][0]:
            (m2, w2, n2), (m1, w1, n1) = blocks[-1], blocks[-2]
            blocks[-2:] = [[(m1 * w1 + m2 * w2) / (w1 + w2), w1 + w2, n1 + n2]]
    return [block[0] for block in blocks for _ in range(block[2])]


def smoothed_upset_rate(games_in_round, gaps):
    """Upset rate by seed gap, forced to fall (never rise) as the gap grows.

    Raw rates for single pairings are noisy (68 games each), so 6-11 can look
    likelier to be upset than 5-12. Pooling adjacent violators removes that
    noise while keeping the data's own shape, including the plateau at small
    gaps that a straight-line logistic fit distorts.
    """
    sample = games_in_round[games_in_round.gap > 0]
    if sample.empty:
        return {g: 0.0 for g in gaps}
    by_gap = sample.groupby("gap").upset.agg(["mean", "count"]).sort_index()
    fitted = isotonic_decreasing(by_gap["mean"], by_gap["count"])
    return {g: float(np.interp(g, by_gap.index, fitted)) for g in gaps}


def underdog_probability(games, slope):
    """Probability that the worse seed wins, under the rating model."""
    return sigmoid(-slope * games.margin)


def build_thresholds(games, slope, multipliers=None, cells=None, pair_multipliers=None):
    """Per round and seed gap: the historical upset rate and the win probability that marks an upset.

    Rates always come from real, committee-seeded games. `cells` (optional) is a
    DataFrame of simulated games seeded the way the projection seeds teams (by
    rating): its underdog probabilities set the thresholds, because rating-based
    seeds are tighter than the committee's and would otherwise rarely reach a
    threshold measured on committee seeds. `multipliers` scale each round's
    target rate; see calibrate_path.
    """
    multipliers = multipliers or {}
    pair_multipliers = pair_multipliers or {}
    games = games.copy()
    games["p_dog"] = underdog_probability(games, slope)
    table = {"rates": {}, "thresholds": {}, "pair_rates": {}, "pair_thresholds": {}, "pairings": {}}
    for rnd in ROUNDS:
        # The Final Four and championship are too few games to fit apart, so they share one curve.
        in_round = games[games["round"].isin((4, 2))] if rnd in (4, 2) else games[games["round"] == rnd]
        gaps = list(range(1, 16))
        rates = smoothed_upset_rate(in_round, gaps)
        table["rates"][str(rnd)] = {str(g): round(r, 4) for g, r in rates.items()}
        if cells is not None:
            sample = cells[cells["round"].isin((4, 2))] if rnd in (4, 2) else cells[cells["round"] == rnd]
        else:
            sample = in_round[in_round.gap > 0]
        thresholds = {}
        for g in gaps:
            # Underdog probabilities of comparable games: the same gap, widened until there are enough.
            for width in range(0, 15):
                cell = sample[(sample.gap - g).abs() <= width]
                if len(cell) >= 25:
                    break
            if len(cell) < 8:
                thresholds[str(g)] = None
                continue
            target = min(rates[g] * multipliers.get(str(rnd), 1.0), 0.95)
            thresholds[str(g)] = round(float(np.quantile(cell.p_dog, 1 - target)), 4)
        table["thresholds"][str(rnd)] = _fill(thresholds)
        # Pairings with the same seed gap are not alike (a 9 beats a 1 far less often than an 11 beats a 3), so each
        # exact pairing gets its own rate, shrunk toward its gap's rate when it has little history, and its own threshold.
        table["pair_rates"][str(rnd)], table["pair_thresholds"][str(rnd)] = {}, {}
        if cells is None or rnd in (4, 2):
            continue
        history = in_round[in_round.gap > 0].groupby(["a_seed", "b_seed"]).upset.agg(["sum", "count"])
        for (fav, dog), simulated in sample.groupby(["fav", "dog"]):
            if len(simulated) < 25:
                continue
            gap_rate = rates[dog - fav]
            seen = history.loc[(fav, dog)] if (fav, dog) in history.index else None
            rate = ((seen["sum"] + SHRINKAGE * gap_rate) / (seen["count"] + SHRINKAGE)) if seen is not None else gap_rate
            table["pair_rates"][str(rnd)][f"{fav}-{dog}"] = round(float(rate), 4)
            target = min(rate * multipliers.get(str(rnd), 1.0) * pair_multipliers.get((rnd, f"{fav}-{dog}"), 1.0), 0.95)
            table["pair_thresholds"][str(rnd)][f"{fav}-{dog}"] = round(float(np.quantile(simulated.p_dog, 1 - target)), 4)
    first = games[games["round"] == 64]
    for (fav, dog), cell in first.groupby(["a_seed", "b_seed"]):
        table["pairings"][f"{fav}-{dog}"] = {
            "games": int(len(cell)), "upsets": int(cell.upset.sum()), "raw_rate": round(float(cell.upset.mean()), 4),
            "rate": table["rates"]["64"][str(dog - fav)], "threshold": table["thresholds"]["64"][str(dog - fav)],
            # The share of these games the picks upset after tuning (the rate times the first round's multiplier).
            "pick_rate": round(min(table["rates"]["64"][str(dog - fav)] * multipliers.get("64", 1.0), 0.95), 4)}
    table["path_multipliers"] = {str(r): round(multipliers.get(str(r), 1.0), 4) for r in ROUNDS}
    table["pair_multipliers"] = {f"{r}|{pair}": round(m, 3) for (r, pair), m in sorted(pair_multipliers.items())}
    return table


def _fill(thresholds):
    """Interpolate gaps with too little history from their neighbors."""
    known = [(int(g), v) for g, v in thresholds.items() if v is not None]
    xs, ys = zip(*known)
    return {g: round(float(np.interp(int(g), xs, ys)), 4) for g in thresholds}


def typical_upsets(games):
    years = games.year.nunique()
    return {str(rnd): round(float(games[games["round"] == rnd].upset.sum() / years), 2) for rnd in ROUNDS}


def upset_range(games):
    """Typical range (25th to 75th percentile) of upsets in a round across real tournaments (complete years only).

    The extremes (the fewest and most ever seen) are too loose for a single projected bracket, which should look
    like a typical March, not the wildest one.
    """
    counts = games.groupby(["year", "round"]).upset.sum().unstack()
    counts = counts[counts.index != 2021]
    return {str(r): [int(np.percentile(counts[r], 25, method="lower")), int(np.percentile(counts[r], 75, method="higher"))] for r in (64, 32, 16, 8)}


def pair_count_limits(games):
    """Typical range (25th to 75th percentile) of upsets per tournament for each first-round pairing.

    There are four games per pairing, and one tournament almost never has all of them (or none of them)
    go the same way: 6-11 has produced one to three upsets in every tournament since 2008.
    """
    first = games[(games["round"] == 64) & (games.gap > 0) & (games.year != 2021)]
    years = sorted(first.year.unique())
    out = {}
    for (fav, dog), cell in first.groupby(["a_seed", "b_seed"]):
        per_year = cell.groupby("year").upset.sum().reindex(years, fill_value=0)
        out[f"{fav}-{dog}"] = [int(np.percentile(per_year, 25, method="lower")), int(np.percentile(per_year, 75, method="higher"))]
    return {"64": out}


def deep_run_limits(prepared, share=0.75):
    """How many seeds 10 and up reached the Sweet 16, Elite Eight, and Final Four in `share` of real tournaments.

    Keyed by the round whose winners advance: "32" winners reach the Sweet 16,
    "16" winners the Elite Eight, "8" winners the Final Four.
    """
    out = {}
    for key, stage in (("32", "sweet_16"), ("16", "elite_8"), ("8", "final_four")):
        counts = sorted(e["double_digit"][stage] for e in prepared)
        out[key] = int(counts[min(len(counts) - 1, math.ceil(share * len(counts)) - 1)])
    return out


def evaluate_thresholds(games, slope):
    """Leave-one-year-out: thresholds built without a year, applied to it."""
    games = games.copy()
    games["p_dog"] = underdog_probability(games, slope)
    flagged, hits, actual, per_year = 0, 0, 0, []
    for year in sorted(games.year.unique()):
        table = build_thresholds(games[games.year != year], slope)["thresholds"]
        test = games[(games.year == year) & (games.gap > 0)]
        flags = np.array([r.p_dog >= table[str(int(r.round))][str(int(r.gap))] for r in test.itertuples()], dtype=bool)
        first = (test["round"] == 64).to_numpy()
        per_year.append({"year": int(year), "first_round_picked": int((flags & first).sum()), "first_round_actual": int(test.upset[first].sum())})
        flagged += int(flags.sum())
        hits += int(test.upset.to_numpy()[flags].sum())
        actual += int(test.upset.sum())
    return {"upsets_flagged": flagged, "flagged_that_happened": hits, "precision": round(hits / max(1, flagged), 3),
            "actual_upsets": actual, "recall": round(hits / max(1, actual), 3), "base_rate": round(actual / max(1, (games.gap > 0).sum()), 3),
            "per_year": per_year}


# --- Backtest: replay real tournaments through the projection's pick logic --

def build_tree(games, year):
    """Rebuild a year's bracket in the projection's structure (four regions of eight first-round games)."""
    season = games[games.year == year]
    by_round = {r: season[season["round"] == r] for r in ROUNDS}
    if len(by_round[64]) != 32:
        return None                                   # 2021 lost two first-round games to forfeits
    team_game = {r: {} for r in ROUNDS}
    for r in ROUNDS:
        for row in by_round[r].itertuples():
            team_game[r][row.a_no] = team_game[r][row.b_no] = row

    def winner(row):
        return row.a_no if row.a_score > row.b_score else row.b_no

    def first_round(row, rnd):
        if rnd == 64:
            return [row]
        previous = ROUNDS[ROUNDS.index(rnd) - 1]
        return [g for team in (row.a_no, row.b_no) for g in first_round(team_game[previous][team], previous)]
    # Regions that meet in a national semifinal sit next to each other.
    regions = []
    for semifinal in by_round[4].itertuples():
        for team in (semifinal.a_no, semifinal.b_no):
            elite_eight = next(g for g in by_round[8].itertuples() if winner(g) == team)
            regions.append(first_round(elite_eight, 8))
    out = []
    for name, region_games in zip("ABCD", regions):
        slots = {}
        for g in region_games:
            for side in "ab":
                slots[getattr(g, f"{side}_seed")] = {
                    "team": getattr(g, f"{side}_no"), "label": getattr(g, side), "seed": getattr(g, f"{side}_seed"), "region": name,
                    "kem": getattr(g, f"{side}_kem"), "kt": getattr(g, f"{side}_kt"), "bem": getattr(g, f"{side}_bem")}
        out.append({"name": name, "games": [{"top": {"seed": s, "teams": [slots[s]], "play_in": False},
                                             "bottom": {"seed": 17 - s, "teams": [slots[17 - s]], "play_in": False}} for s in BRACKET_ORDER]})
    return {"regions": out}


def rating_seeded_tree(games, year):
    """The year's 64 first-round teams re-seeded the way the projection seeds: by rating, in the S-curve."""
    season = games[games.year == year]
    first = season[season["round"] == 64]
    if len(first) != 32:
        return None
    teams = {}
    for g in first.itertuples():
        for side in "ab":
            teams[getattr(g, f"{side}_no")] = {"team": getattr(g, f"{side}_no"), "label": getattr(g, side), "kem": getattr(g, f"{side}_kem"),
                                              "kt": getattr(g, f"{side}_kt"), "bem": getattr(g, f"{side}_bem")}
    ordered = sorted(teams.values(), key=lambda t: -(t["kem"] + t["bem"]) / 2)
    names = ("A", "B", "C", "D")
    slots = {name: {} for name in names}
    for index, team in enumerate(ordered):
        seed = index // 4 + 1
        order = names if seed % 2 else names[::-1]
        team.update(seed=seed, region=order[index % 4])
        slots[team["region"]][seed] = team
    return {"regions": [{"name": name, "games": [{"top": {"seed": s, "teams": [slots[name][s]], "play_in": False},
                                                  "bottom": {"seed": 17 - s, "teams": [slots[name][17 - s]], "play_in": False}}
                                                 for s in BRACKET_ORDER]} for name in names]}


def prepare_years(games, seeding="rating"):
    """Each complete tournament as (bracket, what really happened, predictor).

    seeding="actual" keeps the committee's seeds; "rating" re-seeds by rating,
    as the live projection does.
    """
    prepared = []
    for year in sorted(games.year.unique()):
        actual_tree = build_tree(games, year)
        if actual_tree is None:
            continue
        projection = actual_tree if seeding == "actual" else rating_seeded_tree(games, year)
        ratings = {t["team"]: t for r in projection["regions"] for g in r["games"] for side in ("top", "bottom") for t in g[side]["teams"]}

        def predict(a, b, ratings=ratings):
            ta, tb = ratings[a], ratings[b]
            margin = ((ta["kem"] - tb["kem"]) + (ta["bem"] - tb["bem"])) / 2 * (ta["kt"] + tb["kt"]) / 200
            return 70 + margin / 2, 70 - margin / 2, None, 40, margin
        season = games[games.year == year]
        winners = {r: {(g.a_no if g.a_score > g.b_score else g.b_no) for g in season[season["round"] == r].itertuples()} for r in ROUNDS}
        actual_seed = {t["team"]: t["seed"] for r in actual_tree["regions"] for g in r["games"] for side in ("top", "bottom") for t in g[side]["teams"]}
        prepared.append({"year": int(year), "projection": projection, "predict": predict, "winners": winners,
                         "actual": {r: int(season[season["round"] == r].upset.sum()) for r in ROUNDS},
                         "double_digit": {"sweet_16": sum(actual_seed[t] >= 10 for t in winners[32]), "elite_8": sum(actual_seed[t] >= 10 for t in winners[16]),
                                          "final_four": sum(actual_seed[t] >= 10 for t in winners[8])}})
    return prepared


def simulate_cells(prepared, slope, sims=120, seed=7):
    """Underdog win probabilities for every game in many simulated tournaments of rating-seeded brackets."""
    rng = np.random.default_rng(seed)
    rows = []
    for entry in prepared:
        predict, projection = entry["predict"], entry["projection"]
        cache = {}

        def p_win(a, b):
            if (a["team"], b["team"]) not in cache:
                margin = predict(a["team"], b["team"])[4]
                cache[(a["team"], b["team"])] = float(sigmoid(slope * margin))
            return cache[(a["team"], b["team"])]
        for _ in range(sims):
            regional = []
            for region in projection["regions"]:
                slots = [(g["top"]["teams"][0], g["bottom"]["teams"][0]) for g in region["games"]]
                alive = slots
                for rnd in (64, 32, 16, 8):
                    winners = []
                    for a, b in (alive if rnd == 64 else [(alive[i], alive[i + 1]) for i in range(0, len(alive), 2)]):
                        p = p_win(a, b)
                        gap = abs(a["seed"] - b["seed"])
                        if gap:
                            worse_is_a = a["seed"] > b["seed"]
                            rows.append((rnd, gap, p if worse_is_a else 1 - p, min(a["seed"], b["seed"]), max(a["seed"], b["seed"])))
                        winners.append(a if rng.random() < p else b)
                    alive = winners
                regional.append(alive[0])
            finalists = []
            for a, b in ((regional[0], regional[1]), (regional[2], regional[3])):
                p = p_win(a, b)
                if a["seed"] != b["seed"]:
                    rows.append((4, abs(a["seed"] - b["seed"]), p if a["seed"] > b["seed"] else 1 - p, min(a["seed"], b["seed"]), max(a["seed"], b["seed"])))
                finalists.append(a if rng.random() < p else b)
            a, b = finalists
            if a["seed"] != b["seed"]:
                p = p_win(a, b)
                rows.append((2, abs(a["seed"] - b["seed"]), p if a["seed"] > b["seed"] else 1 - p, min(a["seed"], b["seed"]), max(a["seed"], b["seed"])))
    frame = pd.DataFrame(rows, columns=["round", "gap", "p_dog", "fav", "dog"])
    return frame


ENGINE_ROUNDS = {1: 64, 2: 32, 3: 16, 4: 8, 5: 4, 6: 2}


def replay(prepared, calibration, use_thresholds=True):
    """Run every tournament through the projection's pick procedure."""
    from utility.tournament import simulate_projection
    years = []
    for entry in prepared:
        result = simulate_projection(entry["projection"], entry["predict"],
                                     uncertainty={"calibration": calibration, "use_thresholds": use_thresholds, "trials": 1})
        picks = {r: 0 for r in ROUNDS}
        correct = {r: 0 for r in ROUNDS}
        hits = {r: 0 for r in ROUNDS}
        pairs = {}
        for game in result["games"]:
            r = ENGINE_ROUNDS.get(game["round"])
            if r is None:
                continue
            picks[r] += bool(game.get("upset"))
            correct[r] += game["winner"]["team"] in entry["winners"][r]
            hits[r] += bool(game.get("upset")) and game["winner"]["team"] in entry["winners"][r]
            if "upset" in game:
                seeds = sorted(t["seed"] for t in game["teams"])
                tally = pairs.setdefault((r, f"{seeds[0]}-{seeds[1]}"), [0, 0])
                tally[0] += bool(game["upset"])
                tally[1] += 1
        years.append({"year": entry["year"], "picked": picks, "correct": correct, "upset_hits": hits, "pairs": pairs,
                      "double_digit": {"sweet_16": sum(g["winner"]["seed"] >= 10 for g in result["games"] if g["round"] == 2),
                                       "elite_8": sum(g["winner"]["seed"] >= 10 for g in result["games"] if g["round"] == 3),
                                       "final_four": sum(g["winner"]["seed"] >= 10 for g in result["games"] if g["round"] == 4)}})
    return years


def average(years, key, rounds=ROUNDS):
    return {r: float(np.mean([y[key][r] for y in years])) for r in rounds}


def calibrate_path(games, slope, prepared, cells, iterations=26, tolerance=0.04, use_pairs=True, fit_pairs=True):
    """Fit the thresholds so replayed brackets match real tournaments, round by round and pairing by pairing.

    A game's quantile threshold reproduces the historical upset rate for games
    taken one at a time. The pick procedure is path-dependent, though: it sends
    the likeliest underdogs forward, and those are likelier than average to
    clear the next round's threshold too, and the range and deep-run guards trim
    the extremes. So the replay is the judge:

    * a per-round multiplier on the target rate (through the Elite Eight; the
      Final Four and title follow the model) makes each round's upset count match; and
    * a per-pairing multiplier (rounds two to four, where pairings with the
      same seed gap differ a lot) makes each pairing's picked rate match its own
      historical rate, damped and bounded so thin history cannot swing a threshold.
    """
    multipliers = {str(r): 1.0 for r in ROUNDS}
    pair_multipliers = {}
    bounds, limits, pair_limits = upset_range(games), deep_run_limits(prepared), pair_count_limits(games)
    actual = {r: float(np.mean([e["actual"][r] for e in prepared])) for r in ROUNDS}
    for _ in range(iterations):
        calibration = {"logistic_slope": slope, "upset_range_per_round": bounds, "double_digit_limits": limits,
                       "pair_count_limits": pair_limits, **build_thresholds(games, slope, multipliers, cells, pair_multipliers)}
        if not use_pairs:
            calibration["pair_thresholds"] = {}
        years = replay(prepared, calibration)
        picked = average(years, "picked")
        worst = 0.0
        for r in ROUNDS[:4]:
            ratio = actual[r] / max(picked[r], 0.05)
            worst = max(worst, abs(1 - ratio))
            multipliers[str(r)] = min(3.0, multipliers[str(r)] * ratio ** 0.6)
        if not fit_pairs:
            if worst < tolerance and _ > 4:
                break
            continue
        tally = {}
        for year in years:
            for key, (upsets, count) in year["pairs"].items():
                total = tally.setdefault(key, [0, 0])
                total[0] += upsets
                total[1] += count
        for (r, pair), (upsets, count) in tally.items():
            target = calibration["pair_rates"].get(str(r), {}).get(pair)
            if r in (32, 16, 8) and target and count >= 8:
                ratio = (target * calibration["path_multipliers"][str(r)] + 0.01) / (upsets / count + 0.01)
                pair_multipliers[(r, pair)] = float(np.clip(pair_multipliers.get((r, pair), 1.0) * ratio ** 0.5, 0.3, 3.0))
        if worst < tolerance and _ > 8:
            break
    return multipliers, pair_multipliers


# --- Report ------------------------------------------------------------------

def pairing_error(years, games, rounds=(32, 16, 8), minimum=15):
    """How far each pairing's picked upset rate is from its historical rate (games-weighted), per round and overall."""
    history = games[games.gap > 0].copy()
    history["pair"] = history.a_seed.astype(str) + "-" + history.b_seed.astype(str)
    picked = {}
    for year in years:
        for key, (upsets, count) in year["pairs"].items():
            tally = picked.setdefault(key, [0, 0])
            tally[0] += upsets
            tally[1] += count
    out, total, weight = {}, 0.0, 0
    for r in rounds:
        stats = history[history["round"] == r].groupby("pair").upset.agg(["mean", "count"])
        errors = []
        for pair, row in stats[stats["count"] >= minimum].iterrows():
            upsets, count = picked.get((r, pair), [0, 0])
            if count >= 5:
                errors.append((abs(upsets / count - row["mean"]), row["count"]))
        if errors:
            out[str(r)] = round(sum(e * w for e, w in errors) / sum(w for _, w in errors), 3)
            total += sum(e * w for e, w in errors)
            weight += sum(w for _, w in errors)
    out["overall"] = round(total / max(weight, 1), 3)
    return out


def backtest_summary(prepared, calibration, games=None):
    """What replaying real tournaments through the final pick procedure produced."""
    picked, chalk = replay(prepared, calibration), replay(prepared, calibration, use_thresholds=False)
    rounds = ROUNDS[:4]
    calls = sum(y["picked"][r] for y in picked for r in rounds)
    hits = sum(y["upset_hits"][r] for y in picked for r in rounds)
    return {"tournaments": len(prepared),
            "upsets_picked_per_bracket": {str(r): round(float(np.mean([y["picked"][r] for y in picked])), 2) for r in rounds},
            "upsets_actual_per_tournament": {str(r): round(float(np.mean([e["actual"][r] for e in prepared])), 2) for r in rounds},
            "upset_pick_precision": round(hits / max(1, calls), 3),
            "pairing_rate_error": pairing_error(picked, games) if games is not None else None,
            "correct_picks_per_bracket": {"thresholds": round(sum(float(np.mean([y["correct"][r] for y in picked])) for r in ROUNDS), 1),
                                          "favorite": round(sum(float(np.mean([y["correct"][r] for y in chalk])) for r in ROUNDS), 1)},
            "double_digit_seeds": {key: {"picked": round(float(np.mean([y["double_digit"][key] for y in picked])), 2),
                                         "actual": round(float(np.mean([e["double_digit"][key] for e in prepared])), 2)}
                                   for key in ("sweet_16", "elite_8", "final_four")}}


def build_calibration(games, prepared=None):
    slope = float(fit_logistic(games.margin.to_numpy(), games.a_won.to_numpy())[0])
    cells = simulate_cells(prepared, slope) if prepared else None
    multipliers, pair_multipliers = calibrate_path(games, slope, prepared, cells) if prepared else (None, None)
    thresholds = build_thresholds(games, slope, multipliers, cells, pair_multipliers)
    calibration = {"version": 1, "source": DATASET, "games": int(len(games)), "years": [int(y) for y in sorted(games.year.unique())],
                   "logistic_slope": round(slope, 4), "margin_sd_equivalent": round(1.702 / slope, 2),
                   "typical_upsets_per_round": typical_upsets(games), "upset_range_per_round": upset_range(games),
                   "double_digit_limits": deep_run_limits(prepared) if prepared else {}, "pair_count_limits": pair_count_limits(games), **thresholds}
    if prepared:
        calibration["backtest"] = backtest_summary(prepared, calibration, games)
    return calibration


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help=f"rewrite {CALIBRATION_PATH.name}")
    parser.add_argument("--no-backtest", action="store_true")
    args = parser.parse_args()
    path = download()
    games = load_games(path)
    print(f"{len(games)} games, {games.year.nunique()} tournaments ({games.year.min()}-{games.year.max()})\n")
    print("Upsets (worse seed wins) by round:")
    print(games.groupby("round").upset.agg(["sum", "count", "mean"]).round(3).loc[list(ROUNDS)].to_string(), "\n")
    print("First-round pairings:")
    print(games[games["round"] == 64].groupby(["a_seed", "b_seed"]).upset.agg(["sum", "count", "mean"]).round(3).to_string(), "\n")
    print("Out-of-sample log loss by predictor (lower is better, coin flip = 0.693):")
    for name, value in compare_models(games).items():
        print(f"  {name:28s} {value}")
    prepared = prepare_years(games)
    calibration = build_calibration(games, prepared)
    print(f"\nLogistic slope {calibration['logistic_slope']} per point of margin (equivalent to a {calibration['margin_sd_equivalent']}-point game spread)")
    print(calibration_table(games, calibration["logistic_slope"]).to_string(), "\n")
    print("Per-round multipliers on the target upset rate:", calibration["path_multipliers"], " guards:", calibration["upset_range_per_round"], calibration["double_digit_limits"])
    print("\nFirst-round upset thresholds (underdog win probability needed):")
    for pairing, row in calibration["pairings"].items():
        print(f"  {pairing:6s} games {row['games']}  upsets {row['upsets']:2d}  raw {row['raw_rate']:.3f}  rate used {row['rate']:.3f}  threshold {row['threshold']}")
    check = evaluate_thresholds(games, calibration["logistic_slope"])
    print(f"\nLeave-one-year-out: flagged {check['upsets_flagged']} upsets; {check['flagged_that_happened']} happened "
          f"(precision {check['precision']} vs {check['base_rate']} base rate); recall {check['recall']}")
    if not args.no_backtest:
        picked, chalk = replay(prepared, calibration), replay(prepared, calibration, use_thresholds=False)
        print(f"\nAverage gap between each pairing's picked and historical upset rate: {calibration['backtest']['pairing_rate_error']}")
        print(f"\nPicked upsets that actually happened: {calibration['backtest']['upset_pick_precision']:.1%}")
        print(f"\nBacktest over {len(prepared)} complete tournaments, per bracket:")
        print(f"  {'round':14s} {'actual upsets':>14s} {'picked':>8s} {'correct (thresholds)':>22s} {'correct (always favorite)':>26s}")
        for r in ROUNDS:
            actual = np.mean([e["actual"][r] for e in prepared])
            games_in = {64: 32, 32: 16, 16: 8, 8: 4, 4: 2, 2: 1}[r]
            print(f"  {ROUND_NAMES[r]:14s} {actual:14.2f} {np.mean([y['picked'][r] for y in picked]):8.2f} "
                  f"{np.mean([y['correct'][r] for y in picked]):16.2f}/{games_in:<5d} {np.mean([y['correct'][r] for y in chalk]):20.2f}/{games_in}")
        for key in ("sweet_16", "elite_8"):
            print(f"  seeds 10+ reaching the {key.replace('_', ' ')}: actual {np.mean([e['double_digit'][key] for e in prepared]):.2f}, "
                  f"picked {np.mean([y['double_digit'][key] for y in picked]):.2f}")
        print("  total correct picks per bracket:", round(sum(np.mean([y['correct'][r] for y in picked]) for r in ROUNDS), 1), "with thresholds vs",
              round(sum(np.mean([y['correct'][r] for y in chalk]) for r in ROUNDS), 1), "always picking the favorite")
    if args.write:
        CALIBRATION_PATH.write_text(json.dumps(calibration, indent=1) + "\n")
        print(f"\nWrote {CALIBRATION_PATH}")


if __name__ == "__main__":
    main()
