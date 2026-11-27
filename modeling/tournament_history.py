"""Historical NCAA tournament data: calibrate the game model, measure what each
feature adds, and backtest how the bracket projection picks winners.

    pip install kagglehub          # only this script needs it
    python -m modeling.tournament_history            # report only
    python -m modeling.tournament_history --write    # also rewrite modeling/tournament_calibration.json
    python -m modeling.tournament_history --seeding-only --write   # refit only the seed-list model and NET estimate

Data: https://www.kaggle.com/datasets/nishaanamin/march-madness-data (every
tournament game 2008-2025 with seeds and scores, plus each team's
pre-tournament KenPom and Barttorvik ratings and its AP poll history).

The model
---------
A game's expected margin is pre-tournament adjusted efficiency (KenPom and
Barttorvik averaged, times pace) plus a preseason AP poll term: the gap in the
square roots of the teams' votes in the season's first poll (top 25 only, what
the site's ap_polls table holds). The margin becomes a win probability on a
logistic curve, and both weights are fit together on the games. A unanimous
preseason No. 1 gets about five points over an unranked team. The preseason
poll carries information a single season's efficiency numbers miss (returning
talent, recruits, injuries that heal), so preseason-ranked teams beat their
ratings in March and unranked overachievers fall short of theirs.

How the features were chosen (Nov 2026 study, 1,133 games 2008-2026)
--------------------------------------------------------------------
About 80 pre-tournament features were screened: four factors, shooting splits,
tempo, experience, talent, height, luck, consistency, strength of schedule,
resume metrics, other rating systems (EvanMiya, TeamRankings, RPPF, 538, Elo),
travel distance, conference strength, school and coach tournament history,
preseason KenPom and the AP poll. Features were picked on 2008-2022 by
leave-one-year-out log loss and tested on 2023-2026, which was held out.
- The efficiency margin carries nearly everything. Seed adds nothing once it is in.
- Only the preseason AP poll helped in every test: selected in 92% of
  resampled-year runs and in every nested fold, better out of sample in 2023-26
  (log loss and first-round upset ranking).
- Box-score style (3-point rate, tempo, turnovers, rebounding, free throws,
  height, experience), travel and other rating systems added nothing. Greedy
  forward selection found small in-sample gains from them that made the
  held-out years worse (a nested test confirmed the procedure overfits).
  Gradient-boosted trees on all features did worse than the logistic.
- School tournament history helped 2008-22 but hurt all four held-out years,
  so it is shown for context, not used in the margin.
- Leak: the dataset's "KADJ EM CHANGE" column (preseason to final KenPom) uses
  post-tournament ratings before 2025, so it encodes the results. Never use it.

The bracket
-----------
utility.tournament picks the maximum-expected-points bracket that has as many
first-round upsets as the model expects for the field, as many of them by
double-digit seeds over 1-6 seeds as it expects, and one double-digit Sweet 16
team (every tournament since 2008 has had one). Without those counts every
upset lands on the 8/9 and 7/10 coin flips and no Cinderella is ever picked;
in the backtest the counts cost about six points a bracket (0.6%), within noise. The backtest here
replays each tournament through that rule with weights fit without the year
being scored, so the comparison is out of sample.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

DATASET = "nishaanamin/march-madness-data"
# Kaggle (KenPom-style) names that do not match any Sports Reference display name.
KAGGLE_ALIASES = {"North Carolina St.": "NC State", "Detroit": "Detroit Mercy", "LIU Brooklyn": "LIU",
                  "Louisiana Lafayette": "Louisiana", "Texas A&M Corpus Chris": "Texas A&M-Corpus Christi"}
CALIBRATION_PATH = Path(__file__).with_name("tournament_calibration.json")
ROUNDS = (64, 32, 16, 8, 4, 2)                   # teams left when the round starts
ROUND_NAMES = {64: "First round", 32: "Second round", 16: "Sweet 16", 8: "Elite Eight", 4: "Final Four", 2: "Championship"}
BRACKET_ORDER = (1, 8, 5, 4, 6, 3, 7, 2)         # mirrors utility.bracket_projection


def download():
    try:
        import kagglehub
    except ImportError:
        # Without kagglehub, use the newest copy it already cached.
        cached = sorted((Path.home() / ".cache" / "kagglehub" / "datasets" / DATASET / "versions").glob("*"), key=lambda p: int(p.name))
        if cached:
            return cached[-1]
        raise
    return Path(kagglehub.dataset_download(DATASET))


# --- Loading ---------------------------------------------------------------

def load_preseason_votes(path):
    """{(year, team no): votes} in each season's first AP poll, top 25 only (unranked teams get none)."""
    ap = pd.read_csv(path / "AP Poll Data.csv")
    votes = pd.to_numeric(ap["AP VOTES"], errors="coerce").fillna(0)
    rank = pd.to_numeric(ap["AP RANK"], errors="coerce")
    first = (ap.WEEK == ap.groupby("YEAR").WEEK.transform("min")) & (rank <= 25)
    return ap.assign(votes=votes)[first].groupby(["YEAR", "TEAM NO"]).votes.max().to_dict()


def load_games(path):
    """One row per tournament game, with both teams' pre-tournament ratings and preseason AP votes."""
    matchups = pd.read_csv(path / "Tournament Matchups.csv")
    matchups = matchups[matchups["SCORE"].notna()].copy()
    ratings = pd.read_csv(path / "KenPom Barttorvik.csv")[["YEAR", "TEAM NO", "KADJ EM", "KADJ T", "BADJ EM", "BADJ T"]]
    preseason = load_preseason_votes(path)
    rows = []
    for year, group in matchups.groupby("YEAR"):
        group = group.sort_values("BY YEAR NO", ascending=False).reset_index(drop=True)
        for i in range(0, len(group) - 1, 2):
            a, b = group.iloc[i], group.iloc[i + 1]
            if a["CURRENT ROUND"] != b["CURRENT ROUND"]:
                raise ValueError(f"{year}: rows {i} and {i + 1} are not one game")
            rows.append({"year": int(year), "round": int(a["CURRENT ROUND"]),
                         "a_no": int(a["TEAM NO"]), "a": a["TEAM"], "a_seed": int(a["SEED"]), "a_score": float(a["SCORE"]),
                         "a_ap": float(preseason.get((year, a["TEAM NO"]), 0.0)),
                         "b_no": int(b["TEAM NO"]), "b": b["TEAM"], "b_seed": int(b["SEED"]), "b_score": float(b["SCORE"]),
                         "b_ap": float(preseason.get((year, b["TEAM NO"]), 0.0))})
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
    for column in ("no", "", "seed", "score", "kem", "kt", "bem", "bt", "ap"):
        a = f"a_{column}" if column else "a"
        b = f"b_{column}" if column else "b"
        out.loc[swap, [a, b]] = games.loc[swap, [b, a]].to_numpy()
    for column in ("kenpom_margin", "torvik_margin", "margin"):
        out.loc[swap, column] = -games.loc[swap, column]
    out["a_won"] = (out.a_score > out.b_score).astype(float)
    out["gap"] = out.b_seed - out.a_seed
    out["upset"] = ((out.gap > 0) & (out.a_won == 0)).astype(int)
    out["ap_gap"] = np.sqrt(out.a_ap) - np.sqrt(out.b_ap)
    return out


# --- Win probability -------------------------------------------------------

def sigmoid(x):
    return 1 / (1 + np.exp(-x))


def log_loss(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def fit_logistic(X, y, l2=1e-6, iterations=60):
    """Newton logistic regression with no intercept: every feature is a team-A-minus-team-B gap."""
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


def fit_model(games, preseason=True):
    """Logistic slope per point of margin and, with `preseason`, the preseason AP weight in points per square-root vote."""
    y = games.a_won.to_numpy()
    if not preseason:
        return {"slope": float(fit_logistic(games.margin.to_numpy(), y)[0]), "points_per_sqrt_vote": 0.0}
    beta = fit_logistic(np.c_[games.margin, games.ap_gap], y)
    return {"slope": float(beta[0]), "points_per_sqrt_vote": float(beta[1] / beta[0])}


def auc(score, label):
    """Chance a random positive outranks a random negative (rank form of the Mann-Whitney statistic)."""
    ranks = pd.Series(score).rank().to_numpy()
    positive = np.asarray(label) == 1
    n1, n0 = positive.sum(), (~positive).sum()
    return float((ranks[positive].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)) if n1 and n0 else float("nan")


ABLATION = {
    "seed gap only": ["gap"],
    "KenPom margin": ["kenpom_margin"],
    "Barttorvik margin": ["torvik_margin"],
    "ratings average": ["margin"],
    "ratings + seed gap": ["margin", "gap"],
    "ratings + preseason AP": ["margin", "ap_gap"],
    "ratings + school history": ["margin", "history_gap"],
    "ratings + preseason AP + school history": ["margin", "ap_gap", "history_gap"],
}
SHIPPED = "ratings + preseason AP"


def ablation(games):
    """Leave-one-year-out log loss and first-round upset ranking (AUC) for each candidate feature set."""
    y = games.a_won.to_numpy()
    first = ((games["round"] == 64) & (games.gap > 0)).to_numpy()
    out = {}
    for name, columns in ABLATION.items():
        if not set(columns) <= set(games.columns):
            continue
        X = games[columns].to_numpy(float)
        p = np.zeros(len(games))
        for year in games.year.unique():
            train, test = (games.year != year).to_numpy(), (games.year == year).to_numpy()
            p[test] = sigmoid(X[test] @ fit_logistic(X[train], y[train]))
        out[name] = {"log_loss": round(log_loss(p, y), 4), "first_round_upset_auc": round(auc(1 - p[first], games.upset.to_numpy()[first]), 3),
                     "shipped": name == SHIPPED}
    return out


def calibration_table(games, fit):
    p = sigmoid(fit["slope"] * (games.margin + fit["points_per_sqrt_vote"] * games.ap_gap))
    frame = pd.DataFrame({"p": p, "y": games.a_won})
    frame["bin"] = pd.cut(frame.p, [0, .2, .3, .4, .5, .6, .7, .8, .9, 1.0])
    return frame.groupby("bin", observed=True).agg(games=("y", "size"), predicted=("p", "mean"), actual=("y", "mean")).round(3)


# --- Upset rates (context) ---------------------------------------------------------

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

    Raw rates for single pairings are noisy (68 games each), so pooling adjacent
    violators removes that noise while keeping the data's own shape.
    """
    sample = games_in_round[games_in_round.gap > 0]
    if sample.empty:
        return {g: 0.0 for g in gaps}
    by_gap = sample.groupby("gap").upset.agg(["mean", "count"]).sort_index()
    fitted = isotonic_decreasing(by_gap["mean"], by_gap["count"])
    return {g: float(np.interp(g, by_gap.index, fitted)) for g in gaps}


def first_round_pairings(games):
    first = games[games["round"] == 64]
    rates = smoothed_upset_rate(first, range(1, 16))
    return {f"{fav}-{dog}": {"games": int(len(cell)), "upsets": int(cell.upset.sum()), "raw_rate": round(float(cell.upset.mean()), 4),
                             "rate": round(rates[dog - fav], 4)}
            for (fav, dog), cell in first.groupby(["a_seed", "b_seed"])}


def madness(games):
    """How much March chaos real tournaments have had: deep first-round upsets and double-digit Sweet 16 teams."""
    first = games[games["round"] == 64]
    deep = first[(first.upset == 1) & (first.b_seed >= 11) & (first.a_seed <= 6)]
    def double_digit(rnd):
        """Double-digit seeds winning a game in round `rnd` (32: reaching the Sweet 16, 16: the Elite Eight), per year."""
        played = games[games["round"] == rnd]
        winner_seed = np.where(played.a_won == 1, played.a_seed, played.b_seed)
        return pd.Series(winner_seed >= 10, index=played.year).groupby(level=0).sum()
    sweet_16, elite_8 = double_digit(32), double_digit(16)
    years = games.year.nunique()

    def seed_sums(rnd):
        """Seed sum of the teams that won round `rnd` (64: the round-of-32 field ... 2: the champion), complete years."""
        played = games[games["round"] == rnd]
        winner_seed = pd.Series(np.where(played.a_won == 1, played.a_seed, played.b_seed), index=played.year)
        full = played.groupby("year").size() == rnd // 2
        totals = winner_seed.groupby(level=0).sum()[full[full].index]
        return {"p25": round(float(totals.quantile(0.25))), "median": round(float(totals.median())),
                "p75": round(float(totals.quantile(0.75))), "min": int(totals.min()), "max": int(totals.max()), "years": int(len(totals)),
                "lowest_seed": int(winner_seed.max())}

    def seed_counts(rnd):
        """Average number of each seed among the teams that won round `rnd`, over complete years."""
        played = games[games["round"] == rnd]
        full = played.groupby("year").size() == rnd // 2
        played = played[played.year.isin(full[full].index)]
        winner_seed = pd.Series(np.where(played.a_won == 1, played.a_seed, played.b_seed))
        counts = winner_seed.value_counts() / full.sum()
        return {str(int(seed)): round(float(counts.get(seed, 0.0)), 3) for seed in range(1, 17)}

    return {"deep_first_round_upsets": round(len(deep) / years, 2), "double_digit_sweet_16": round(float(sweet_16.mean()), 2),
            "tournaments_with_double_digit_sweet_16": int((sweet_16 > 0).sum()), "double_digit_elite_8": round(float(elite_8.mean()), 2),
            "tournaments_with_double_digit_elite_8": int((elite_8 > 0).sum()), "tournaments": int(len(sweet_16)),
            # Keyed by the bracket engine's round: 1 = first-round winners (the round-of-32 field) ... 6 = the champion.
            "round_seed_sums": {str(number): seed_sums(rnd) for number, rnd in enumerate(ROUNDS, 1)},
            # The historical pillars the bracket is built around: {round: {seed: average winners of that seed}}.
            "round_seed_counts": {str(number): seed_counts(rnd) for number, rnd in enumerate(ROUNDS, 1)}}


def typical_upsets(games):
    years = games.year.nunique()
    return {str(rnd): round(float(games[games["round"] == rnd].upset.sum() / years), 2) for rnd in ROUNDS}


# --- Backtest: replay real tournaments through the projection's pick logic --

def _team(row, side, region=None):
    return {"team": getattr(row, f"{side}_no"), "label": getattr(row, side), "seed": getattr(row, f"{side}_seed"), "region": region,
            "kem": getattr(row, f"{side}_kem"), "kt": getattr(row, f"{side}_kt"), "bem": getattr(row, f"{side}_bem"), "ap": getattr(row, f"{side}_ap")}


def build_tree(games, year):
    """Rebuild a year's bracket in the projection's structure (four regions of eight first-round games)."""
    season = games[games.year == year]
    by_round = {r: season[season["round"] == r] for r in ROUNDS}
    if len(by_round[64]) != 32:
        return None                                   # 2021 lost a first-round game to a forfeit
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
        slots = {getattr(g, f"{side}_seed"): _team(g, side, name) for g in region_games for side in "ab"}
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
            teams[getattr(g, f"{side}_no")] = _team(g, side)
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
        prepared.append({"year": int(year), "projection": projection, "predict": predict, "ratings": ratings, "winners": winners,
                         "actual": {r: int(season[season["round"] == r].upset.sum()) for r in ROUNDS}})
    return prepared


ENGINE_ROUNDS = {1: 64, 2: 32, 3: 16, 4: 8, 5: 4, 6: 2}
POINTS = {64: 10, 32: 20, 16: 40, 8: 80, 4: 160, 2: 320}
_PLAIN = {"deep_upsets": None, "cinderellas": 0, "elite_eight_cinderellas": 0, "seed_sums": None}


def _strategies():
    """The page's brackets (utility.tournament.BRACKET_STRATEGIES) plus research baselines."""
    from utility.tournament import BRACKET_STRATEGIES, STRATEGY_SETTINGS
    out = {"ratings_max_ev": {"preseason": False, "upset_quota": None, **_PLAIN},
           "ratings_calibrated": {"preseason": False, "upset_quota": "calibrated", **_PLAIN},
           "first_round_count_only": {"preseason": True, "upset_quota": "calibrated", **_PLAIN},
           "realistic": {"preseason": True, "upset_quota": "calibrated", "deep_upsets": "calibrated", "cinderellas": 1, "elite_eight_cinderellas": 0,
                         "seed_sums": None},
           "max_expected_points": {"preseason": True, "upset_quota": None, **_PLAIN}}
    for key, settings in BRACKET_STRATEGIES.items():
        out[key] = {"preseason": True, **{k: settings[k] for k in STRATEGY_SETTINGS}}
    return out


def replay(prepared, games, preseason=True, upset_quota="calibrated", deep_upsets="calibrated", cinderellas=1, elite_eight_cinderellas=0,
           seed_sums=None, seed_credit_cap=None, seed_counts=None):
    """Score each tournament's projected bracket against what happened.

    The weights are refit without the year being scored, so the scores are out of sample.
    """
    from utility.tournament import preseason_margin, simulate_projection
    years = []
    for entry in prepared:
        train = games[games.year != entry["year"]]
        fit = fit_model(train, preseason)
        weight, ratings = fit["points_per_sqrt_vote"], entry["ratings"]
        # Historical chaos from the other years only, for strategies that play at least a typical March.
        calibration = {"logistic_slope": fit["slope"], "typical_upsets_per_round": typical_upsets(train), "madness": madness(train)}
        config = {"calibration": calibration, "upset_quota": upset_quota, "deep_upsets": deep_upsets, "cinderellas": cinderellas,
                  "elite_eight_cinderellas": elite_eight_cinderellas, "seed_sums": seed_sums, "seed_credit_cap": seed_credit_cap, "seed_counts": seed_counts, "strategies": False,
                  "preseason_margin": lambda a, b: preseason_margin(ratings[a]["ap"], ratings[b]["ap"], weight)}
        result = simulate_projection(entry["projection"], entry["predict"], uncertainty=config)
        correct, points, upsets, hits, deep, deep_hits, cinderellas_picked, cinderella_hits = {r: 0 for r in ROUNDS}, 0, 0, 0, 0, 0, 0, 0
        elite_eight_picked = elite_eight_hits = 0
        picked_seeds = {r: [] for r in ROUNDS}
        for game in result["games"]:
            r = ENGINE_ROUNDS.get(game["round"])
            if r is None:
                continue
            picked_seeds[r].append(int(game["winner"]["seed"]))
            hit = game["winner"]["team"] in entry["winners"][r]
            correct[r] += hit
            points += POINTS[r] * hit
            if r == 64 and game.get("upset"):
                upsets += 1
                hits += hit
                loser = next(t for t in game["teams"] if t["team"] != game["winner"]["team"])
                if game["winner"]["seed"] >= 11 and loser["seed"] <= 6:
                    deep += 1
                    deep_hits += hit
            if r == 32 and game["winner"]["seed"] >= 10:
                cinderellas_picked += 1
                cinderella_hits += hit
            if r == 16 and game["winner"]["seed"] >= 10:
                elite_eight_picked += 1
                elite_eight_hits += hit
        years.append({"year": entry["year"], "correct": correct, "points": points, "first_round_upsets": upsets, "first_round_upset_hits": hits,
                      "deep_upsets": deep, "deep_upset_hits": deep_hits, "cinderellas": cinderellas_picked, "cinderella_hits": cinderella_hits,
                      "elite_eight_cinderellas": elite_eight_picked, "elite_eight_hits": elite_eight_hits,
                      "expected_points": result["uncertainty"]["expected_points"], "champion": result["champion"]["team"] in entry["winners"][2],
                      "picked_seeds": picked_seeds})
    return years


def _summary(years):
    picked = sum(y["first_round_upsets"] for y in years)
    rate = lambda hits, n: round(sum(y[hits] for y in years) / sum(y[n] for y in years), 3) if sum(y[n] for y in years) else None
    return {"deep_upsets_picked": round(float(np.mean([y["deep_upsets"] for y in years])), 2), "deep_upset_precision": rate("deep_upset_hits", "deep_upsets"),
            "cinderellas_picked": round(float(np.mean([y["cinderellas"] for y in years])), 2), "cinderella_precision": rate("cinderella_hits", "cinderellas"),
            "elite_eight_cinderellas_picked": round(float(np.mean([y["elite_eight_cinderellas"] for y in years])), 2),
            "elite_eight_cinderella_precision": rate("elite_eight_hits", "elite_eight_cinderellas"),"correct_picks": round(float(np.mean([sum(y["correct"].values()) for y in years])), 2),
            "points": round(float(np.mean([y["points"] for y in years])), 1),
            "expected_points": round(float(np.mean([y["expected_points"] for y in years])), 1),
            "first_round_upsets_picked": round(picked / len(years), 2),
            "first_round_upset_precision": round(sum(y["first_round_upset_hits"] for y in years) / picked, 3) if picked else None,
            "champions_right": int(sum(y["champion"] for y in years)),
            "correct_by_round": {str(r): round(float(np.mean([y["correct"][r] for y in years])), 2) for r in ROUNDS}}


def backtest_summary(games):
    """Replay every complete tournament with the committee's real seeds under each pick strategy."""
    prepared = prepare_years(games, seeding="actual")
    summary = {"tournaments": len(prepared), "scoring": "10-20-40-80-160-320 (1920 possible)", "seeding": "committee",
               "actual_first_round_upsets": round(float(np.mean([e["actual"][64] for e in prepared])), 2)}
    for name, strategy in _strategies().items():
        summary[name] = _summary(replay(prepared, games, **strategy))
    return summary


# --- School history (context; tested in the ablation, not used in the margin) ---

def load_history_records(connection):
    with connection.cursor() as cursor:
        cursor.execute("SELECT season, school_slug, school, coach_slug, coach, since, games, ncaa_result, ncaa_wins, "
                       "career_ncaa, career_sweet_16, career_final_four, career_titles FROM coach_seasons")
        columns = [column[0] for column in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def school_slugs(names, records, aliases=None):
    """Kaggle team name -> Sports Reference school slug, through every display name the school has had.

    `aliases` is the site's name_mappings (source name -> canonical name).
    """
    by_name = {row["school"].replace("–", "-"): row["school_slug"] for row in records}
    aliases = aliases or {}
    out = {}
    for name in names:
        raw = name.strip()
        state = raw.replace(" St.", " State")
        for candidate in (raw, KAGGLE_ALIASES.get(raw, ""), state, raw.replace("Saint ", "St. "), aliases.get(raw, ""), aliases.get(state, "")):
            if candidate in by_name:
                out[name] = by_name[candidate]
                break
    return out


def attach_history(games, records, aliases=None):
    """Add each side's pre-tournament weighted tournament wins and their gap (A minus B)."""
    from utility.program_history import school_history
    slugs = school_slugs(set(games.a) | set(games.b), records, aliases)
    missing = sorted((set(games.a) | set(games.b)) - set(slugs))
    if missing:
        raise ValueError(f"No Sports Reference school for: {', '.join(missing)}")
    wins = {year: school_history(records, int(year)) for year in games.year.unique()}
    out = games.copy()
    for side in "ab":
        out[f"{side}_history"] = [wins[year].get(slugs[name], {}).get("weighted_wins", 0.0) for year, name in zip(out.year, out[side])]
    out["history_gap"] = out.a_history - out.b_history
    return out


SELECTION_DATASET = "andrewsundberg/college-basketball-dataset"
POWER_CONFERENCES = {"B10", "SEC", "B12", "ACC", "BE", "P12"}


def selection_model(path=None):
    """At-large selection: logit = intercept + wab x WAB + log_rank x ln(quality rank), fit on every non-champion 2013-2026.

    Every Division I team from the all-team Torvik files; tournament teams' wins above bubble are taken from before the
    tournament (the all-team files count postseason games). Labels from Resumes.csv bid types. Used by utility.field_odds.
    Returns None when the all-team dataset is not downloaded.
    """
    root = Path(path) if path else None
    if root is None:
        cached = sorted((Path.home() / ".cache" / "kagglehub" / "datasets" / SELECTION_DATASET / "versions").glob("*"), key=lambda p: int(p.name))
        if not cached:
            return None
        root = cached[-1]
    frames = [pd.read_csv(root / "cbb.csv")]
    for extra in sorted(root.glob("cbb2*.csv")):
        year = 2000 + int(extra.stem[3:])
        if year > frames[0].YEAR.max():
            frames.append(pd.read_csv(extra).assign(YEAR=year))
    teams = pd.concat(frames, ignore_index=True)
    teams = teams[teams.YEAR != 2020]
    data = download()
    pre = pd.read_csv(data / "KenPom Barttorvik.csv")[["YEAR", "TEAM", "WAB"]].rename(columns={"WAB": "WAB_PRE"})
    bids = pd.read_csv(data / "Resumes.csv")[["YEAR", "TEAM", "BID TYPE"]]
    teams = teams.merge(pre, on=["YEAR", "TEAM"], how="left").merge(bids, on=["YEAR", "TEAM"], how="left")
    teams["wab"] = np.where(teams.WAB_PRE.notna(), teams.WAB_PRE, teams.WAB)
    teams["log_rank"] = np.log(teams.assign(em=teams.ADJOE - teams.ADJDE).groupby("YEAR").em.rank(ascending=False))
    candidates = teams[teams["BID TYPE"] != "Auto"]
    y = (candidates["BID TYPE"] == "At-Large").to_numpy(float)
    X = np.c_[np.ones(len(candidates)), candidates[["wab", "log_rank"]].to_numpy(float)]
    beta = fit_logistic(X, y, l2=1e-3)
    hits = slots = 0
    for year in sorted(candidates.YEAR.unique()):
        train, test = (candidates.YEAR != year).to_numpy(), (candidates.YEAR == year).to_numpy()
        b = fit_logistic(X[train], y[train], l2=1e-3)
        k = int(y[test].sum())
        hits += y[test][np.argsort(-(X[test] @ b))[:k]].sum()
        slots += k
    return {"intercept": round(float(beta[0]), 4), "wab": round(float(beta[1]), 4), "log_rank": round(float(beta[2]), 4),
            "years": [int(y) for y in sorted(candidates.YEAR.unique())], "at_large_picked_right": round(hits / slots, 3),
            "source": SELECTION_DATASET}


# Q3/Q4 losses and power conference add nothing out of sample (and take on backwards signs next to SOR), so they stay out.
SEEDING_FEATURES = ("wab", "log_quality_rank", "log_sor_rank", "q1_wins", "q12_wins", "auto_bid")


def _seeding_frame(data):
    """Every NCAA tournament team since the team sheet's NET era (2019): its seed and the Selection Sunday features
    the forecast can also project. Pre-tournament wins above bubble and KenPom rank (Torvik/KenPom file), strength of
    record rank and NET quadrant record (team sheets), automatic bid, and power conference (the Pac-12 through 2024;
    kept for study, not in the shipped model)."""
    kb = pd.read_csv(data / "KenPom Barttorvik.csv")[["YEAR", "TEAM NO", "CONF", "SEED", "WAB", "KADJ EM RANK"]]
    resumes = pd.read_csv(data / "Resumes.csv")[["YEAR", "TEAM NO", "Q1 W", "Q1 PLUS Q2 W", "Q3 Q4 L", "BID TYPE"]]
    sheets = pd.read_csv(data / "Teamsheet Ranks.csv")[["YEAR", "TEAM NO", "SOR"]]
    frame = kb.merge(resumes, on=["YEAR", "TEAM NO"]).merge(sheets, on=["YEAR", "TEAM NO"])
    frame = frame[frame.SEED.notna() & frame.SOR.notna()].copy()
    power = frame.CONF.isin(POWER_CONFERENCES - {"P12"}) | ((frame.CONF == "P12") & (frame.YEAR <= 2024))
    return pd.DataFrame({
        "year": frame.YEAR.astype(int), "seed": frame.SEED.astype(int), "wab": frame.WAB,
        "log_quality_rank": np.log(frame["KADJ EM RANK"]), "log_sor_rank": np.log(frame.SOR.clip(lower=1)),
        "q1_wins": frame["Q1 W"], "q12_wins": frame["Q1 PLUS Q2 W"], "q34_losses": frame["Q3 Q4 L"],
        "auto_bid": (frame["BID TYPE"] == "Auto").astype(float), "power": power.astype(float)})


def _fit_pairwise(frame, features, l2=1e-2):
    """Pairwise logistic: for two teams of one year on different seed lines, P(the first is seeded better)."""
    differences, outcomes = [], []
    for _, group in frame.groupby("year"):
        X, seed = group[list(features)].to_numpy(float), group.seed.to_numpy()
        i, j = np.triu_indices(len(group), 1)
        keep = seed[i] != seed[j]
        differences.append(X[i[keep]] - X[j[keep]])
        outcomes.append((seed[i[keep]] < seed[j[keep]]).astype(float))
    X, y = np.vstack(differences), np.concatenate(outcomes)
    beta = np.zeros(X.shape[1])
    for _ in range(60):
        p = 1 / (1 + np.exp(-X @ beta))
        w = p * (1 - p) + 1e-9
        step = np.linalg.solve((X.T * w) @ X + l2 * np.eye(len(beta)), X.T @ (y - p) - l2 * beta)
        beta += step
        if abs(step).max() < 1e-9:
            break
    return beta


def _seed_lines(score, seeds):
    """The year's real seed lines handed out in score order (best score, best line)."""
    out = np.empty(len(seeds))
    out[np.argsort(-score, kind="stable")] = np.sort(seeds)
    return out


def seeding_model(data=None):
    """The committee's seed list: score = sum of weight x feature (SEEDING_FEATURES); a higher score is a better seed.

    Fit as a pairwise logistic on which of two teams the committee seeded higher, every tournament 2019-2026. Out of
    sample (leave one year out, the year's real seed lines handed out in score order) it puts 59% of teams on their
    exact line and misses by 0.54 lines on average, against 51% and 0.70 for wins above bubble and quality rank alone.
    """
    frame = _seeding_frame(data or download())
    def backtest(features):
        errors = []
        for year in sorted(frame.year.unique()):
            train, test = frame[frame.year != year], frame[frame.year == year]
            beta = _fit_pairwise(train, features)
            errors.append(np.abs(_seed_lines(test[list(features)].to_numpy(float) @ beta, test.seed.to_numpy()) - test.seed.to_numpy()))
        return np.concatenate(errors)
    errors = backtest(SEEDING_FEATURES)
    baseline = backtest(("wab", "log_quality_rank"))
    seeds = np.concatenate([frame[frame.year == year].seed.to_numpy() for year in sorted(frame.year.unique())])
    top = seeds <= 10
    beta = _fit_pairwise(frame, SEEDING_FEATURES)
    return {"weights": {name: round(float(value), 4) for name, value in zip(SEEDING_FEATURES, beta)},
            "years": [int(y) for y in sorted(frame.year.unique())], "teams": int(len(frame)),
            "backtest": {"exact_line": round(float((errors == 0).mean()), 3), "mean_line_error": round(float(errors.mean()), 3),
                         "seeds_1_10_mean_line_error": round(float(errors[top].mean()), 3),
                         "seeds_1_10_two_or_more_off": round(float((errors[top] >= 2).mean()), 3),
                         "baseline_wab_and_quality": {"exact_line": round(float((baseline == 0).mean()), 3),
                                                      "mean_line_error": round(float(baseline.mean()), 3)}},
            "source": "nishaanamin/march-madness-data (KenPom Barttorvik, Resumes, Teamsheet Ranks)"}


def _team_key(name, aliases):
    """A loose school-name key that lines up Torvik's and the NCAA's spellings ("St." / "State", "Saint")."""
    import re
    name = aliases.get(name, name).lower().replace("&", "and").replace("saint ", "st ").replace("st. ", "st ")
    name = re.sub(r"\(.*?\)", "", name.replace("state", "st").replace("'", "").replace(".", ""))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", name).split())


def net_estimate_model(connection=None):
    """NET rank from efficiency rank, wins-above-bubble rank and winning percentage, for when the NET is not out yet.

    Fit by least squares on every Division I team's Selection Sunday NET in 2025-26 (the stored snapshot) against
    Torvik's numbers that day (andrewsundberg/college-basketball-dataset, cbb26.csv). Ten-fold cross-validated, it
    misses a top-100 team's NET by about 5 places (87% within 10), against 8 for efficiency rank alone; on 2019-2025
    tournament teams it misses by about 4. Returns None without the snapshot or the dataset.
    """
    cached = sorted((Path.home() / ".cache" / "kagglehub" / "datasets" / SELECTION_DATASET / "versions").glob("*"), key=lambda p: int(p.name))
    if not cached or not (cached[-1] / "cbb26.csv").exists():
        return None
    try:
        if connection is None:
            from utility.db import get_db_connection
            connection = get_db_connection()
        with connection.cursor() as cursor:
            cursor.execute("SELECT rankings FROM bracket_net_snapshots WHERE season = '2025-26' ORDER BY snapshot_date DESC LIMIT 1")
            row = cursor.fetchone()
            cursor.execute("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type = 'team'")
            aliases = dict(cursor.fetchall())
    except Exception:
        return None
    if not row:
        return None
    net = pd.DataFrame(json.loads(row[0]) if isinstance(row[0], str) else row[0])
    teams = pd.read_csv(cached[-1] / "cbb26.csv", encoding="utf-8-sig")
    teams["key"] = teams.TEAM.map(lambda n: _team_key(n, aliases))
    net["key"] = net.team.map(lambda n: _team_key(n, aliases))
    data = teams.merge(net[["key", "net_rank"]], on="key")
    X = np.c_[np.ones(len(data)), (data.ADJOE - data.ADJDE).rank(ascending=False), data.WAB.rank(ascending=False), data.W / data.G]
    beta = np.linalg.lstsq(X, data.net_rank.to_numpy(float), rcond=None)[0]
    return {"weights": dict(zip(("intercept", "quality_rank", "wab_rank", "win_pct"), (round(float(b), 4) for b in beta))),
            "season": "2025-26", "teams": int(len(data)), "source": "NET snapshot 2026-03-15 + " + SELECTION_DATASET + " cbb26.csv"}


def build_calibration(games, backtest=True):
    fit = fit_model(games)
    margin_only = fit_model(games, preseason=False)
    table = ablation(games)
    calibration = {"version": 4, "source": DATASET, "games": int(len(games)), "years": [int(y) for y in sorted(games.year.unique())],
                   "logistic_slope": round(fit["slope"], 4), "margin_sd_equivalent": round(1.702 / fit["slope"], 2),
                   "preseason": {"feature": "square root of votes in the season's first AP poll, top 25 only",
                                 "points_per_sqrt_vote": round(fit["points_per_sqrt_vote"], 4),
                                 "unanimous_number_one_points": round(fit["points_per_sqrt_vote"] * 40, 2),
                                 "margin_only_slope": round(margin_only["slope"], 4),
                                 "log_loss": {"ratings_only": table["ratings average"]["log_loss"], "with_preseason": table[SHIPPED]["log_loss"]}},
                   "typical_upsets_per_round": typical_upsets(games), "madness": madness(games), "pairings": first_round_pairings(games), "ablation": table}
    selection = selection_model()
    if selection:
        calibration["selection"] = selection
    calibration["seeding"] = seeding_model()
    net = net_estimate_model()
    if net:
        calibration["net_estimate"] = net
    if backtest:
        calibration["backtest"] = backtest_summary(games)
    return calibration


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help=f"rewrite {CALIBRATION_PATH.name}")
    parser.add_argument("--no-backtest", action="store_true")
    parser.add_argument("--seeding-only", action="store_true", help="refit only the seed-list model and the NET estimate (with --write, update just those entries)")
    args = parser.parse_args()
    if args.seeding_only:
        seeding, net = seeding_model(), net_estimate_model()
        print(json.dumps({"seeding": seeding, "net_estimate": net}, indent=1))
        if args.write:
            calibration = json.loads(CALIBRATION_PATH.read_text())
            calibration["seeding"] = seeding
            if net:
                calibration["net_estimate"] = net
            CALIBRATION_PATH.write_text(json.dumps(calibration, indent=1) + "\n")
            print(f"\nWrote the seeding entry of {CALIBRATION_PATH}")
        return
    games = load_games(download())
    try:
        from utility.db import get_db_connection
        with get_db_connection() as connection:
            records = load_history_records(connection)
            with connection.cursor() as cursor:
                cursor.execute("SELECT source_name, canonical_name FROM name_mappings WHERE mapping_type = 'team'")
                aliases = dict(cursor.fetchall())
        if records:
            games = attach_history(games, records, aliases)
    except Exception as error:                         # school history only feeds the ablation table
        print(f"School history unavailable ({error}); the ablation skips it\n")
    print(f"{len(games)} games, {games.year.nunique()} tournaments ({games.year.min()}-{games.year.max()})\n")
    print("Upsets (worse seed wins) by round:")
    print(games.groupby("round").upset.agg(["sum", "count", "mean"]).round(3).loc[list(ROUNDS)].to_string(), "\n")
    calibration = build_calibration(games, backtest=not args.no_backtest)
    print("Leave-one-year-out log loss (coin flip = 0.693) and first-round upset AUC by feature set:")
    for name, row in calibration["ablation"].items():
        print(f"  {name:42s} {row['log_loss']:.4f}  {row['first_round_upset_auc']:.3f}{'  <- shipped' if row['shipped'] else ''}")
    pre = calibration["preseason"]
    print(f"\nLogistic slope {calibration['logistic_slope']} per point (a {calibration['margin_sd_equivalent']}-point spread); "
          f"preseason AP {pre['points_per_sqrt_vote']} points per sqrt vote ({pre['unanimous_number_one_points']} for a unanimous No. 1)")
    print(calibration_table(games, fit_model(games)).to_string(), "\n")
    if not args.no_backtest:
        bt = calibration["backtest"]
        print(f"Backtest over {bt['tournaments']} tournaments (committee seeds, {bt['scoring']}); real first rounds averaged {bt['actual_first_round_upsets']} upsets:")
        for name in _strategies():
            row = bt[name]
            precision = f"{row['first_round_upset_precision']:.0%}" if row["first_round_upset_precision"] is not None else "-"
            print(f"  {name:30s} correct {row['correct_picks']:5.2f}/63  points {row['points']:6.1f}  R1 upsets {row['first_round_upsets_picked']:4.2f} "
                  f"(hit {precision}), deep {row['deep_upsets_picked']:4.2f}, double-digit S16 {row['cinderellas_picked']:4.2f} E8 {row['elite_eight_cinderellas_picked']:4.2f}  champions {row['champions_right']}/{bt['tournaments']}")
        m = calibration["madness"]
        print(f"  real tournaments: {m['deep_first_round_upsets']} deep first-round upsets and {m['double_digit_sweet_16']} double-digit Sweet 16 teams a year "
              f"(at least one in {m['tournaments_with_double_digit_sweet_16']} of {m['tournaments']})")
    if args.write:
        CALIBRATION_PATH.write_text(json.dumps(calibration, indent=1) + "\n")
        print(f"\nWrote {CALIBRATION_PATH}")


if __name__ == "__main__":
    main()
