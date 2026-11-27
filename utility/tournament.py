"""Tournament metadata and point-in-time bracket simulation."""

import copy
import hashlib
import json
import math
import re
from pathlib import Path

from modeling.adjusted_efficiency import TOURNAMENT_SETTINGS

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tournament_brackets (
    season TEXT PRIMARY KEY, source_url TEXT NOT NULL, starts_on DATE NOT NULL,
    announced_on DATE NOT NULL, bracket_json JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS bracket_net_snapshots (
    season TEXT NOT NULL, snapshot_date DATE NOT NULL, source_url TEXT NOT NULL,
    rankings JSONB NOT NULL, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (season, snapshot_date)
);
CREATE TABLE IF NOT EXISTS bracket_simulations (
    season TEXT NOT NULL, cutoff_date DATE NOT NULL, model_version TEXT NOT NULL,
    projection_json JSONB NOT NULL, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (season, cutoff_date, model_version)
);
"""

ROUND_NAMES = ("First round", "Second round", "Sweet 16", "Elite Eight", "Final Four", "Championship")

# Points a correct pick earns in each round: standard bracket-pool scoring, which doubles every round
# (10-20-40-80-160-320, 1920 in all). The Opening Round is rarely scored, so it carries a token point.
# Picks follow the projected points; this table only reports what the bracket is expected to score.
ROUND_POINTS = {0: 1, 1: 10, 2: 20, 3: 40, 4: 80, 5: 160, 6: 320}
# An underdog at least this likely to win is listed as an upset to watch, whether or not it is picked.
UPSET_WATCH_PROBABILITY = 0.35
# How many first-round upsets the bracket picks. "calibrated": as many as the model expects for this field
# (round of the sum of every underdog's chance), which averages about what real tournaments have had.
# An int forces that many; None leaves the count to expected points alone (close to chalk).
DEFAULT_UPSET_QUOTA = "calibrated"
# Of those, how many are double-digit seeds (11-16) beating a 1-6 seed. The cheapest upsets are 8/9 and 7/10
# coin flips, so without this count every pick lands there; real first rounds have had about five a year of
# these deeper upsets. "calibrated" uses the model's expected number, an int forces it, None turns it off.
DEFAULT_DEEP_UPSETS = "calibrated"
# Double-digit seeds (10-16) picked into the Sweet 16. Every tournament since 2008 has had at least one
# (about two a year), but no single one is ever likely enough to be picked on expected points alone.
# 1 picks the one that costs the fewest expected points (when the model expects at least half of one).
DEFAULT_CINDERELLAS = 1
# The bracket the page offers: sensible, historically backed chaos rather than maximum expected points.
# Each bracket is calibrated to how real tournaments look round by round: the seed sum of the teams that win each
# round (the round-of-32 field, the Sweet 16, ... the champion) is held to a historical band from every tournament
# since 2008 ("typical": the middle half, 25th-75th percentile; "wild": median to 75th; or one level: "median",
# "p25", "p75"). The bracket is built a round at a time (_pick_by_round): reach the band, then fill it with the
# likeliest results in the games actually played.
# The older count settings (upset_quota, deep_upsets, cinderellas, elite_eight_cinderellas) still work when given:
# an int, None (off), "calibrated" (the model's expected number) or "at_least_history".
BRACKET_STRATEGIES = {
    # Built around the historical pillars: how many of each seed win each round in real tournaments (2008-2026),
    # with the model's matchup probabilities deciding who pulls off the upsets and who survives (_pick_by_seed_counts).
    # seed_counts is the price, in log-probability, of each team away from a pillar. Backtest over 16 tournaments with
    # the committee's seeds, out of sample: weight 2 scores 926 points a year (the old seed-sum method: 830) with the
    # most realistic shape of any weight tried, and picks 8.8 first-round upsets a year (real: 8.9).
    "best": {"label": "Best", "upset_quota": None, "deep_upsets": None, "cinderellas": 0, "elite_eight_cinderellas": 0,
             "seed_sums": None, "seed_credit_cap": None, "seed_counts": 2.0},
}
DEFAULT_STRATEGY = "best"
STRATEGY_SETTINGS = ("upset_quota", "deep_upsets", "cinderellas", "elite_eight_cinderellas", "seed_sums", "seed_credit_cap", "seed_counts")

# Include the scoring, the rating settings, the preseason weight and the upset rule in the cache key so changing any regenerates saved brackets.
def _field_settings():
    from utility import conference_tournaments, field_odds
    return (field_odds.SIMULATIONS, field_odds.RATING_DRIFT, field_odds.GAME_SLOPE, field_odds.HOME_COURT, field_odds.BUBBLE_RANK,
            field_odds.REGULAR_SEASON_GAMES, field_odds.MAX_REGULAR_SEASON_GAMES, sorted(field_odds.DEFAULT_SELECTION.items()), repr(sorted(conference_tournaments.FORMATS.items())))


def _preseason_weight():
    try:
        return json.loads((Path(__file__).resolve().parents[1] / "modeling" / "tournament_calibration.json").read_text()).get("preseason", {}).get("points_per_sqrt_vote")
    except (OSError, ValueError):
        return None


MODEL_VERSION = 'round-by-round-v61-' + hashlib.sha256(repr((sorted(ROUND_POINTS.items()), sorted(TOURNAMENT_SETTINGS.items()), _preseason_weight(), _field_settings(),
                                                         DEFAULT_STRATEGY, sorted((k, sorted(v.items())) for k, v in BRACKET_STRATEGIES.items()))).encode()).hexdigest()[:12]




def parse_tournament(html, season):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    games, regions = [], []

    def build_game(lines, region, round_number, slot):
        teams = []
        source_url = None
        for line in lines:
            team_link = line.select_one('a[href*="/schools/"]')
            score_link = line.select_one('a[href*="/boxscores/"]')
            seed = line.find("span", recursive=False)
            if team_link is None:
                continue
            teams.append({"team": team_link.get_text(" ", strip=True),
                          "seed": int(seed.text) if seed and seed.text.strip().isdigit() else None,
                          "score": int(score_link.text) if score_link and score_link.text.strip().isdigit() else None})
            if score_link:
                source_url = "https://www.sports-reference.com" + score_link["href"]
        if len(teams) != 2:
            return None
        match = re.search(r"/boxscores/(\d{4}-\d{2}-\d{2})", source_url or "")
        return {"id": f"{region}-{round_number}-{slot}", "region": region, "round": round_number,
                "slot": slot, "teams": teams, "date": match[1] if match else None,
                "source_url": source_url, "gameid": None}

    for region_node in soup.select("#brackets > div[id]"):
        region = region_node["id"].title()
        national = region.lower() == "national"
        if not national:
            regions.append(region)
        for index, round_node in enumerate(region_node.select(".round")):
            for slot, node in enumerate(round_node.find_all("div", recursive=False)):
                game = build_game(node.find_all("div", recursive=False), region, index + (5 if national else 1), slot)
                if game:
                    games.append(game)
    # First Four is printed in paragraphs, outside the regional brackets.
    for paragraph in soup.select("p"):
        heading = paragraph.find("strong", recursive=False)
        if not heading or "First Four" not in heading.text:
            continue
        region = heading.text.replace("First Four", "").strip()
        links = paragraph.select('a[href*="/schools/"]')
        for index in range(0, len(links), 2):
            pair = links[index:index + 2]
            if len(pair) != 2:
                continue
            teams, box_url = [], None
            for link in pair:
                score = link.find_next("a", href=lambda value: value and "/boxscores/" in value)
                seed_node = link.find_previous("strong", string=re.compile(r"^\d+$"))
                if not score:
                    raise ValueError("First Four is missing its box-score link")
                teams.append({"team": link.get_text(" ", strip=True), "seed": int(seed_node.text) if seed_node else None,
                              "score": int(score.text) if score.text.isdigit() else None})
                box_url = "https://www.sports-reference.com" + score["href"]
            match = re.search(r"/boxscores/(\d{4}-\d{2}-\d{2})", box_url)
            games.append({"id": f"{region}-0-{index // 2}", "region": region, "round": 0,
                          "slot": index // 2, "teams": teams, "date": match[1] if match else None,
                          "source_url": box_url, "gameid": None})
    first = [g for g in games if g["round"] == 1]
    if len(regions) != 4 or len(first) != 32 or len({t["team"] for g in first for t in g["teams"]}) != 64:
        raise ValueError("Tournament source does not contain a complete 64-team main bracket")
    dates = [g["date"] for g in games if g["date"]]
    if not dates:
        raise ValueError("Tournament source has no game dates")
    return {"season": season, "regions": regions, "games": games, "starts_on": min(dates)}


def actual_as_of(bracket, cutoff):
    """Reconstruct participants from the first round and preceding winners.

    Later source rounds are used for placement, never to reveal a future winner.
    """
    result = copy.deepcopy(bracket)
    result["field"] = list({team["team"]: {**team, "score": None}
                            for game in bracket["games"] if game["round"] <= 1
                            for team in game["teams"]}.values())
    by_region = {region: {} for region in result["regions"]}
    winner_regions = {}
    play_ins = [game for game in result["games"] if game["round"] == 0]
    for game in sorted(result["games"], key=lambda g: (g["round"], g["region"], g["slot"])):
        played = bool(game.get("date") and game["date"] <= cutoff and all(t.get("score") is not None for t in game["teams"]))
        if game["round"] > 1:
            # Regional rounds have fixed pairwise advancement paths.
            if game["round"] <= 4:
                previous = by_region[game["region"]].get(game["round"] - 1, [])
                pair = previous[game["slot"] * 2:game["slot"] * 2 + 2]
                game["teams"] = [copy.deepcopy(g.get("winner") or {"team": "TBD", "seed": None}) for g in pair]
            elif game["round"] == 5:
                game["teams"] = [copy.deepcopy(winner_regions.get(region) or {"team": "TBD", "seed": None}) for region in game.get("source_regions", [])]
            else:
                semis = sorted((g for g in result["games"] if g["round"] == 5), key=lambda g: g["slot"])
                game["teams"] = [copy.deepcopy(g.get("winner") or {"team": "TBD", "seed": None}) for g in semis]
        elif game["round"] == 1:
            for team in game["teams"]:
                play_in = next((p for p in play_ins if p["region"] == game["region"] and any(t["team"] == team["team"] for t in p["teams"])), None)
                if play_in and not play_in.get("winner"):
                    team.update(team=" / ".join(t["team"] for t in play_in["teams"]), score=None, logo_url=None)
        source_scores = game.get("scores", {})
        for team in game["teams"]:
            team["score"] = source_scores.get(team["team"]) if played else None
        game["played"] = played
        game["winner"] = copy.deepcopy(max(game["teams"], key=lambda t: t["score"])) if played and len(game["teams"]) == 2 and all(t["score"] is not None for t in game["teams"]) else None
        if not game["winner"]:
            game["played"] = False
        if game["region"] in by_region:
            by_region[game["region"]].setdefault(game["round"], []).append(game)
            if game["round"] == 4 and game["winner"]:
                winner_regions[game["region"]] = game["winner"]
        if not game["played"]:
            game["gameid"] = None
            game["source_url"] = None
        game.pop("scores", None)
    result["completed_games"] = sum(game["played"] for game in result["games"])
    final = next((game for game in result["games"] if game["round"] == 6), None)
    result["champion"] = final.get("winner") if final else None
    return result




# --- Game model -----------------------------------------------------------
#
# A game's win probability comes from an ensemble margin (our opponent-adjusted
# model blended with KenPom) plus a preseason AP poll term, pushed through a
# logistic curve fit to every NCAA tournament game since 2008 (see
# modeling/tournament_history.py, which also documents the feature study).
#
# Every team's chance of reaching every round is computed exactly over all the
# ways the bracket can play out. The bracket is then the one with the most
# expected points (10-20-40-80-160-320) among brackets that pick a set number of
# first-round upsets: by default as many as the model expects for the field,
# which tracks the eight or nine a real March has. The exact search picks the
# upsets that cost the least, so it takes the closest underdogs and avoids
# knocking out a team it has going deep.

CALIBRATION_PATH = Path(__file__).resolve().parents[1] / "modeling" / "tournament_calibration.json"
ROUND_KEYS = {0: None, 1: "64", 2: "32", 3: "16", 4: "8", 5: "4", 6: "2"}
FALLBACK_CALIBRATION = {"logistic_slope": 0.16, "years": [], "games": 0, "typical_upsets_per_round": {}, "pairings": {}}
DEFAULT_UNCERTAINTY = {"calibration": None, "round_points": ROUND_POINTS,
                       # Our own model is shrunk toward average until a team has played a fair number of games, so
                       # KenPom carries the margin early. The model's share grows to at most `model_weight_max`.
                       "model_weight_max": 0.5, "model_full_games": 30,
                       # Which bracket is the main one, and whether to also return the others in result["strategies"].
                       # Passing upset_quota / deep_upsets / cinderellas overrides the main bracket's settings.
                       "strategy": DEFAULT_STRATEGY, "strategies": True}


def load_calibration():
    try:
        return json.loads(CALIBRATION_PATH.read_text())
    except (OSError, ValueError):
        return FALLBACK_CALIBRATION


def _sigmoid(x):
    return 1 / (1 + math.exp(-x))


def preseason_margin(votes_a, votes_b, points_per_sqrt_vote):
    """Points added to A's margin for the preseason AP poll: the weight times the gap in square-root votes.

    Votes are from the season's first poll, top 25 only (0 for unranked teams). Square roots make the step
    from unranked to ranked count for more than the step from 10th to 1st, which fit the games best.
    """
    if not points_per_sqrt_vote or not math.isfinite(points_per_sqrt_vote):
        return 0.0
    return points_per_sqrt_vote * (math.sqrt(max(0.0, votes_a or 0.0)) - math.sqrt(max(0.0, votes_b or 0.0)))


def ensemble_margin(model_margin, kenpom_margin, games, config):
    """Blend our model's projected margin with KenPom's, trusting ours more as teams play more games."""
    if kenpom_margin is None:
        return model_margin
    if model_margin is None:
        return kenpom_margin
    weight = config["model_weight_max"] * min(1.0, (games or 0) / config["model_full_games"])
    return weight * model_margin + (1 - weight) * kenpom_margin


def win_probability(model_margin, kenpom_margin=None, games=None, config=None):
    """Probability that team A beats team B."""
    config = {**DEFAULT_UNCERTAINTY, **(config or {})}
    calibration = config["calibration"] or load_calibration()
    return _sigmoid(calibration["logistic_slope"] * ensemble_margin(model_margin, kenpom_margin, games, config))


def _unpack(prediction):
    """predict() returns (points_a, points_b[, margin_sd[, games[, kenpom_margin]]])."""
    values = tuple(prediction) + (None,) * (5 - len(tuple(prediction)))
    return values[:5]


def _leaf(team):
    return {"leaf": True, "team": team, "pick": team["team"], "dist": {team["team"]: 1.0}}


def _node(round_number, region, slot, left, right):
    return {"leaf": False, "round": round_number, "region": region, "slot": slot, "children": (left, right)}


def _build_tree(regions):
    """The bracket as a tree of games. Returns (root, games in play order)."""
    nodes = []

    def game(round_number, region, slot, left, right):
        node = _node(round_number, region, slot, left, right)
        nodes.append(node)
        return node

    region_roots = []
    for region in regions:
        slots = {}
        for entry in region["games"]:
            for side in (entry["top"], entry["bottom"]):
                if side["play_in"]:
                    slots[side["seed"]] = game(0, region["name"], side["seed"], _leaf(side["teams"][0]), _leaf(side["teams"][1]))
                else:
                    slots[side["seed"]] = _leaf(side["teams"][0])
        alive = [game(1, region["name"], index, slots[entry["top"]["seed"]], slots[entry["bottom"]["seed"]])
                 for index, entry in enumerate(region["games"])]
        region_roots.append(alive)
    # Regional rounds are played across all regions before the next round starts.
    for round_number in (2, 3, 4):
        region_roots = [[game(round_number, region["name"], i // 2, alive[i], alive[i + 1]) for i in range(0, len(alive), 2)]
                        for region, alive in zip(regions, region_roots)]
    champions = [alive[0] for alive in region_roots]
    # Projected regions pair up for the national bracket; that pairing is an estimate.
    semis = [game(5, "National", i // 2, champions[i], champions[i + 1]) for i in (0, 2)]
    root = game(6, "National", 0, semis[0], semis[1])
    order = {node_id: index for index, node_id in enumerate(map(id, nodes))}
    nodes.sort(key=lambda node: (node["round"], order[id(node)]))
    return root, nodes


def _solve(node, p_win):
    """Bottom-up: each team's exact chance to win this game slot in the real tournament."""
    if node["leaf"]:
        return
    left, right = node["children"]
    _solve(left, p_win)
    _solve(right, p_win)
    node["dist"] = {team: reach * sum(other_reach * p_win(team, rival) for rival, other_reach in other["dist"].items())
                    for side, other in ((left, right), (right, left)) for team, reach in side["dist"].items()}


def expected_first_round_upsets(nodes, seed_of):
    """How many first-round upsets the model expects: each underdog's chance of winning its game, summed."""
    total = 0.0
    for node in nodes:
        if node["round"] != 1:
            continue
        left, right = (set(child["dist"]) for child in node["children"])
        seeds = {side: min(seed_of(team) for team in teams) for side, teams in (("l", left), ("r", right))}
        worse = left if seeds["l"] > seeds["r"] else right if seeds["r"] > seeds["l"] else set()
        total += sum(node["dist"][team] for team in worse)
    return total


def _is_deep(winner_seed, loser_seed):
    """A first-round upset by a double-digit seed (11-16) over a 1-6 seed."""
    return winner_seed >= 11 and loser_seed <= 6


def _is_cinderella(seed):
    return seed >= 10


def _pick_bracket(root, round_points, seed_of, quota, deep_bonus=0.0, cinderella_bonus=0.0, elite_eight_bonus=0.0, seed_bonus=None,
                  credit_cap=None, lowest_seed=None):
    """Pick every game: the bracket with the most expected points that has exactly `quota` first-round upsets.

    Solved exactly over the tree. For each game slot and each team that could win it, keep the best
    expected points of the games below for every count of first-round upsets picked there; a slot's
    value adds the points for that pick times the chance the team really wins the slot (node["dist"]).
    With `quota` None the count is free, which is the plain maximum-expected-points bracket.
    `deep_bonus`, `cinderella_bonus` and `elite_eight_bonus` add value to deep first-round upsets and to
    double-digit Sweet 16 and Elite Eight picks; `seed_bonus` ({round: value per seed number}, positive or
    negative) moves each round's seed sum; with `credit_cap`, a pick from the second round on earns credit for at
    most that seed number, and a seed lower than any that has won the round (`lowest_seed[round]`) earns none (Lagrange multipliers: _pick_with_targets tunes them so the bracket has a target count of each,
    and the result is then the best bracket with those counts). The returned value includes the bonuses.
    Requires node["dist"] (see _solve). Sets node["pick"] on every game node.
    """
    first_round_games = sum(1 for _ in _walk(root) if not _["leaf"] and _["round"] == 1)
    size = first_round_games + 1
    neg = -math.inf

    def leaf_values(node):
        values = [neg] * size
        values[0] = 0.0
        return {node["pick"]: (values, None)}

    def envelope(side, group_of):
        """For each upset count, the best rival on `side` (grouped by whether beating it is an upset, and its bonus)."""
        out = {}
        for team, (values, _) in side.items():
            best, arg = out.setdefault(group_of(team), ([neg] * size, [None] * size))
            for k, value in enumerate(values):
                if value > best[k]:
                    best[k], arg[k] = value, team
        return out

    def solve(node):
        if node["leaf"]:
            node["_values"] = leaf_values(node)
            return node["_values"]
        left, right = (solve(child) for child in node["children"])
        points = round_points.get(node["round"], 0)
        out = {}
        for own, other in ((left, right), (right, left)):
            for team, (values, _) in own.items():
                first = node["round"] == 1
                rivals = envelope(other, lambda rival: (int(first and seed_of(team) > seed_of(rival)),
                                                        deep_bonus if first and _is_deep(seed_of(team), seed_of(rival)) else 0.0))
                best, arg = [neg] * size, [None] * size
                for (shift, bonus), (rival_best, rival_arg) in rivals.items():
                    for k_own, own_value in enumerate(values):
                        if own_value == neg:
                            continue
                        for k_other, other_value in enumerate(rival_best):
                            k = k_own + k_other + shift
                            if other_value == neg or k >= size:
                                continue
                            if own_value + other_value + bonus > best[k]:
                                best[k], arg[k] = own_value + other_value + bonus, (rival_arg[k_other], k_own, k_other)
                gain = points * node["dist"][team]
                if seed_bonus and node["round"] in seed_bonus:
                    credit = seed_of(team) if not credit_cap or node["round"] < 2 else min(seed_of(team), credit_cap)
                    if lowest_seed and seed_of(team) > lowest_seed.get(node["round"], 99):
                        credit = 0
                    gain += seed_bonus[node["round"]] * credit
                if _is_cinderella(seed_of(team)):
                    gain += cinderella_bonus if node["round"] == 2 else elite_eight_bonus if node["round"] == 3 else 0.0
                out[team] = ([value + gain if value != neg else neg for value in best], arg)
        node["_values"] = out
        return out

    values = solve(root)
    if quota is None:
        champion, k = max(((team, k) for team, (v, _) in values.items() for k in range(size) if v[k] != neg),
                          key=lambda pair: values[pair[0]][0][pair[1]])
    else:
        k = max(0, min(int(quota), first_round_games))
        champion = max(values, key=lambda team: values[team][0][k])
        if values[champion][0][k] == neg:
            raise ValueError(f"No bracket has exactly {k} first-round upsets")

    def assign(node, team, k):
        if node["leaf"]:
            return
        node["pick"] = team
        rival, k_own, k_other = node["_values"][team][1][k]
        left, right = node["children"]
        own, other = (left, right) if team in left["_values"] else (right, left)
        assign(own, team, k_own)
        assign(other, rival, k_other)

    assign(root, champion, k)
    expected = values[champion][0][k]
    for node in _walk(root):
        node.pop("_values", None)
    return expected


def _pick_by_round(nodes, p_win, seed_of, sum_targets, lowest_seed=None, top_seed_targets=None):
    """Round by round: hit each round's seed-sum target, then fill it with the likeliest results.

    `top_seed_targets` ({round: count}) is how many 1 seeds should win that round (normally the model's own expected
    number, rounded), weighed together with the seed-sum target (a 1 seed off target counts like 3 seed points).
    Without it the sum is cheapest to reach by keeping one Cinderella alive while every 1 seed advances, a combination
    real tournaments almost never produce.

    In every round, each game's two possible winners are the teams the bracket has already advanced. The winners are
    chosen so the round's seed sum lands as close as it can to `sum_targets[round]`, and among choices that do, the one
    whose winners are jointly most likely in their actual matchups (largest summed log win chance). A seed lower than
    any that has won the round (`lowest_seed[round]`) is only picked if both teams are. Rounds without a target (and
    the Opening Round) go to the likelier team. Exact: a knapsack over the round's games. Sets node["pick"].
    """
    lowest_seed = lowest_seed or {}
    rounds = sorted({node["round"] for node in nodes})
    by_round = {number: [node for node in nodes if node["round"] == number] for number in rounds}

    def options(number):
        """Each game's possible winners (the teams the bracket advanced into it) with their log win chances."""
        out = []
        for node in by_round[number]:
            a, b = (child["pick"] for child in node["children"])
            p = p_win(a, b)
            choices = [(a, math.log(max(p, 1e-12))), (b, math.log(max(1 - p, 1e-12)))]
            limit = lowest_seed.get(number, 99)
            out.append([c for c in choices if seed_of(c[0]) <= limit] or choices)
        return out

    def knapsack(choices):
        """best[(seed sum, 1 seeds)] = (log likelihood, winners): the likeliest winners for every reachable outcome."""
        best = {(0, 0): (0.0, [])}
        for allowed in choices:
            step = {}
            for (total, ones), (score, chosen) in best.items():
                for team, logp in allowed:
                    key = (total + seed_of(team), ones + (seed_of(team) == 1))
                    if key not in step or score + logp > step[key][0]:
                        step[key] = (score + logp, chosen + [team])
            best = step
        return best

    def miss(number, key):
        """Distance from the round's targets, in seed points: a 1 seed off target counts like 3 points of seed sum
        (about what a 1 seed's loss adds), so neither target is bought at any price of the other."""
        target = (sum_targets or {}).get(number)
        if target is None:
            return 0
        low, high = target if isinstance(target, (tuple, list)) else (target, target)
        ones_target = (top_seed_targets or {}).get(number)
        return max(low - key[0], key[0] - high, 0) + (3 * abs(key[1] - ones_target) if ones_target is not None else 0)

    for index, number in enumerate(rounds):
        games = by_round[number]
        if (sum_targets or {}).get(number) is None:
            for node, allowed in zip(games, options(number)):
                node["pick"] = max(allowed, key=lambda c: c[1])[0]
            continue
        best = knapsack(options(number))
        following = rounds[index + 1] if index + 1 < len(rounds) else None
        candidates = sorted(best, key=lambda k: (miss(number, k), -best[k][0]))
        if following is not None and (sum_targets or {}).get(following) is not None:
            # One round of look-ahead: a choice that strands the next round (say a Cinderella history says can't go
            # further) loses to one that lets both rounds land. Ties go to the likelier picks.
            def total_miss(key):
                for node, team in zip(games, best[key][1]):
                    node["pick"] = team
                ahead = knapsack(options(following))
                return miss(number, key) + min(miss(following, k) for k in ahead)
            scored = {key: total_miss(key) for key in candidates[:40]}
            choice = min(scored, key=lambda k: (scored[k], miss(number, k), -best[k][0]))
        else:
            choice = candidates[0]
        for node, team in zip(games, best[choice][1]):
            node["pick"] = team


def _pick_by_seed_counts(nodes, seed_of, seed_counts, weight, lowest_seed=None):
    """The whole bracket at once: the likeliest picks, held near how many of each seed real tournaments advance.

    `seed_counts` is {round: {seed: average winners}} from every tournament since 2008 (round 1's winners are the
    round-of-32 field ... round 6's is the champion): the historical pillars. Each pick earns the log of its chance to
    win that slot in the real tournament (node["dist"], every matchup on its path included), so the model decides
    who pulls off the upsets and who survives; each round's seed counts pay `weight` per team away from the pillar.
    A seed lower than any that has won a round (`lowest_seed`) can't win it. Solved exactly as one integer program
    over every round together, so no round strands the next. Sets node["pick"].
    """
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp
    lowest_seed = lowest_seed or {}
    games = [node for node in nodes if not node["leaf"]]
    index = {}
    costs = []
    upper = []
    for g, node in enumerate(games):
        for team, p in node["dist"].items():
            index[(g, team)] = len(costs)
            costs.append(-math.log(max(p, 1e-9)))
            upper.append(0.0 if node["round"] >= 1 and seed_of(team) > lowest_seed.get(node["round"], 99) else 1.0)
    picks = len(costs)
    rounds = sorted({int(r) for r in seed_counts if any(node["round"] == int(r) for node in games)})
    deviation = {(r, seed): picks + i for i, (r, seed) in enumerate((r, seed) for r in rounds for seed in range(1, 17))}
    size = picks + len(deviation)
    costs += [weight] * len(deviation)
    rows, low, high = [], [], []

    def row(entries, lo, hi):
        vector = np.zeros(size)
        for column, value in entries:
            vector[column] += value
        rows.append(vector)
        low.append(lo)
        high.append(hi)

    position = {id(node): g for g, node in enumerate(games)}
    for g, node in enumerate(games):
        row([(index[(g, team)], 1.0) for team in node["dist"]], 1, 1)              # one winner per game
        for team in node["dist"]:                                                    # who wins a game won the one below
            child = next(c for c in node["children"] if team in c["dist"])
            if not child["leaf"]:
                row([(index[(g, team)], 1.0), (index[(position[id(child)], team)], -1.0)], -np.inf, 0)
    for r in rounds:                                                                 # |seed count - pillar| <= deviation
        for seed in range(1, 17):
            target = float(seed_counts[str(r)].get(str(seed), 0.0))
            members = [(index[(g, team)], 1.0) for g, node in enumerate(games) if node["round"] == r
                       for team in node["dist"] if seed_of(team) == seed]
            row(members + [(deviation[(r, seed)], -1.0)], -np.inf, target)
            row(members + [(deviation[(r, seed)], 1.0)], target, np.inf)
    result = milp(np.array(costs), constraints=LinearConstraint(np.array(rows), low, high),
                  integrality=np.r_[np.ones(picks), np.zeros(len(deviation))],
                  bounds=Bounds(np.zeros(size), np.r_[upper, np.full(len(deviation), np.inf)]))
    if not result.success:
        raise RuntimeError(f"Bracket optimization failed: {result.message}")
    for g, node in enumerate(games):
        node["pick"] = max(node["dist"], key=lambda team: result.x[index[(g, team)]])


def bracket_counts(nodes, seed_of):
    """(first-round upsets, deep first-round upsets, double-digit Sweet 16 teams, double-digit Elite Eight teams,
    {round: seed sum of that round's winners}) in the picked bracket."""
    upsets = deep = cinderellas = elite_eight = 0
    sums = {}
    for node in nodes:
        if node["round"] >= 1:
            sums[node["round"]] = sums.get(node["round"], 0) + seed_of(node["pick"])
    for node in nodes:
        if node["round"] == 1:
            loser = next(c["pick"] for c in node["children"] if c["pick"] != node["pick"])
            upsets += seed_of(node["pick"]) > seed_of(loser)
            deep += _is_deep(seed_of(node["pick"]), seed_of(loser))
        elif node["round"] == 2:
            cinderellas += _is_cinderella(seed_of(node["pick"]))
        elif node["round"] == 3:
            elite_eight += _is_cinderella(seed_of(node["pick"]))
    return upsets, deep, cinderellas, elite_eight, sums


def expected_madness(nodes, seed_of):
    """The model's expected deep first-round upsets and double-digit Sweet 16 and Elite Eight teams for the field."""
    deep = cinderellas = elite_eight = 0.0
    for node in nodes:
        if node["round"] == 1:
            left, right = (set(child["dist"]) for child in node["children"])
            for own, other in ((left, right), (right, left)):
                if min(seed_of(t) for t in other) <= 6:
                    deep += sum(node["dist"][t] for t in own if _is_deep(seed_of(t), min(seed_of(o) for o in other)))
        elif node["round"] in (2, 3):
            mass = sum(p for t, p in node["dist"].items() if _is_cinderella(seed_of(t)))
            if node["round"] == 2:
                cinderellas += mass
            else:
                elite_eight += mass
    return deep, cinderellas, elite_eight


def _pick_with_targets(root, nodes, round_points, seed_of, quota, deep_target=None, cinderella_target=None, elite_eight_target=None,
                       sum_targets=None, credit_cap=None, lowest_seed=None, steps=10, passes=3):
    """The likeliest bracket meeting the targets: `quota` first-round upsets, at least `deep_target` deep ones,
    `cinderella_target` double-digit Sweet 16 teams and `elite_eight_target` double-digit Elite Eight teams, and each
    round's seed sum as close as it can get to `sum_targets[round]`.

    Each target has a bonus (a Lagrange multiplier) found by bisection: the smallest that reaches a count target, and
    for a seed sum the value (positive or negative) whose bracket lands closest to it. Passes repeat because rounds
    interact. Returns bracket_counts of the final bracket.
    """
    bonus = {"deep": 0.0, "cinderella": 0.0, "elite_eight": 0.0}
    seed_bonus = {r: 0.0 for r in (sum_targets or {})}
    limit = 4.0 * max(round_points.values())

    def run():
        _pick_bracket(root, round_points, seed_of, quota, bonus["deep"], bonus["cinderella"], bonus["elite_eight"], seed_bonus, credit_cap, lowest_seed)
        return bracket_counts(nodes, seed_of)

    def bisect(key, target, index):
        bonus[key] = 0.0
        if not target or run()[index] >= target:
            return
        low, high = 0.0, limit
        for _ in range(steps + 2):
            bonus[key] = (low + high) / 2
            if run()[index] >= target:
                high = bonus[key]
            else:
                low = bonus[key]
        bonus[key] = high

    def calibrate(round_number, target):
        """The round's bonus (positive or negative) whose bracket lands closest to the target, others held fixed."""
        start = seed_bonus[round_number]
        seed_bonus[round_number] = 0.0
        if abs(run()[4].get(round_number, 0) - target) < 0.5:
            return
        low, high = -limit / 4, limit / 4
        best = (abs(run()[4].get(round_number, 0) - target), 0.0)
        seed_bonus[round_number] = start
        current = abs(run()[4].get(round_number, 0) - target)
        if current < best[0]:
            best = (current, start)
        for _ in range(steps):
            seed_bonus[round_number] = (low + high) / 2
            total = run()[4].get(round_number, 0)
            if abs(total - target) < best[0]:
                best = (abs(total - target), seed_bonus[round_number])
            if total >= target:
                high = seed_bonus[round_number]
            else:
                low = seed_bonus[round_number]
        seed_bonus[round_number] = best[1]

    def miss():
        sums = run()[4]
        return sum(abs(sums.get(r, 0) - t) / max(t, 1) for r, t in (sum_targets or {}).items())

    best_fit = None
    for number in range(passes):
        bisect("deep", deep_target, 1)
        bisect("cinderella", cinderella_target, 2)
        bisect("elite_eight", elite_eight_target, 3)
        order = sorted(sum_targets or {})
        for round_number in (order if number % 2 == 0 else order[::-1]):
            calibrate(round_number, sum_targets[round_number])
        if sum_targets:
            fit = miss()
            if best_fit is None or fit < best_fit[0]:
                best_fit = (fit, dict(seed_bonus))
    if best_fit:
        seed_bonus.update(best_fit[1])
    return run()


def path_odds(root, slot_team, p_win):
    """A team's chance to win each round from a given round-of-64 slot, taking over `slot_team`'s place.

    Exact given the rest of the bracket: at every game on the path, the chance to win is summed over who the
    other side could send there (its solved node["dist"]). `p_win(rival)` is the team's chance to beat `rival`.
    Returns {round: chance to win that round's game}, conditional on starting in the slot. Requires _solve.
    """
    parent, holder = {}, None
    for node in _walk(root):
        if node["leaf"]:
            if node["pick"] == slot_team:
                holder = node
            continue
        for child in node["children"]:
            parent[id(child)] = node
    if holder is None:
        raise KeyError(slot_team)
    node, below, reach, out = parent.get(id(holder)), holder, 1.0, {}
    while node is not None:
        if node["round"] >= 1:
            other = next(child for child in node["children"] if child is not below)
            reach *= sum(share * p_win(rival) for rival, share in other["dist"].items())
            out[node["round"]] = reach
        below, node = node, parent.get(id(node))
    return out


def _walk(node):
    yield node
    if not node["leaf"]:
        for child in node["children"]:
            yield from _walk(child)


def simulate_projection(projection, predict, uncertainty=None):
    """Pick a winner for every game in a fixed, pre-tournament bracket.

    `predict(a, b)` returns (points_a, points_b[, margin_sd[, games[, kenpom_margin]]]).
    Without `uncertainty` the team predicted to score more advances and the
    cells show the predicted points. With it, each game's margin is the points
    blended with KenPom plus the optional `preseason_margin(a, b)` term; that
    margin becomes a calibrated win probability, and every team's chance to
    reach every round is computed exactly. The picks then follow a strategy
    (BRACKET_STRATEGIES; "best" maximizes expected points), and the cells show
    each team's chance to win the game, not points, since the margin alone no
    longer decides who advances. result["strategies"] holds every strategy's
    bracket from the same probabilities; result["games"] is the main one.
    """
    config = {**DEFAULT_UNCERTAINTY, **uncertainty} if uncertainty is not None else None
    calibration = (config["calibration"] or load_calibration()) if config else None
    result = copy.deepcopy(projection)
    teams = {team["team"]: team for region in result["regions"] for entry in region["games"]
             for side in (entry["top"], entry["bottom"]) for team in side["teams"]}
    cache, margins = {}, {}

    def prediction(a, b):
        key = (a, b)
        if key not in cache:
            cache[key] = _unpack(predict(a, b))
        return cache[key]

    def rank_key(name):
        team = teams[name]
        return (-(team.get("seed") or 99), -(team.get("selection_rank") or team.get("net_rank") or 999))

    def margin(a, b):
        """Projected points a scores over b."""
        key = (a, b)
        if key not in margins:
            score_a, score_b, _, games, kenpom = prediction(a, b)
            value = score_a - score_b
            if config is not None:
                value = ensemble_margin(value, kenpom, games, config)
                if config.get("preseason_margin"):
                    value += config["preseason_margin"](a, b)
            margins[key], margins[(b, a)] = value, -value
        return margins[key]

    def p_win(a, b):
        return _sigmoid(calibration["logistic_slope"] * margin(a, b))

    def winner(a, b):
        return a if (round(margin(a, b), 9), rank_key(a)) > (0, rank_key(b)) else b

    def seed_of(name):
        return teams[name].get("seed") or 0

    root, nodes = _build_tree(result["regions"])
    result["region_names"] = [region["name"] for region in result["regions"]]
    if not config:
        # Only the games actually played need a prediction to pick the bracket.
        for node in nodes:
            node["pick"] = winner(*(child["pick"] for child in node["children"]))
        result["games"] = []
        for number, node in enumerate(nodes, 1):
            a, b = (child["pick"] for child in node["children"])
            score_a, score_b, _, _, _ = prediction(a, b)
            sides = [{**teams[name], "score": round(float(score), 1)} for name, score in zip((a, b), (score_a, score_b))]
            pick = 0 if node["pick"] == a else 1
            result["games"].append({"id": f"projected-{number}", "teams": sides, "winner": sides[pick], "region": node["region"],
                                    "round": node["round"], "slot": node["slot"], "gameid": None, "played": False})
        result["champion"] = result["games"][-1]["winner"]
        return result

    _solve(root, p_win)
    points = config["round_points"]
    expected_upsets = expected_first_round_upsets(nodes, seed_of)
    expected_deep, expected_cinderellas, expected_elite_eight = expected_madness(nodes, seed_of)
    history = calibration.get("madness") or {}
    typical = calibration.get("typical_upsets_per_round") or {}

    # How many 1 seeds the model expects to survive each round (Sweet 16, Elite Eight, Final Four); the brackets match it.
    top_seed_targets = {number: round(sum(p for node in nodes if node["round"] == number for team, p in node["dist"].items() if seed_of(team) == 1))
                        for number in (2, 3, 4)}

    def pick(settings):
        """Pick the bracket for one strategy and describe it (games, champion, expected points, upset counts)."""
        mode, deep_mode, cinderella_mode, elite_eight_mode, sums_mode, credit_cap, counts_weight = (settings.get(key) for key in STRATEGY_SETTINGS)
        history_sums = history.get("round_seed_sums") or {}
        bands = {"typical": ("p25", "p75"), "wild": ("median", "p75")}
        if sums_mode in bands:
            sum_targets = {int(r): (levels[bands[sums_mode][0]], levels[bands[sums_mode][1]]) for r, levels in history_sums.items()}
        else:
            sum_targets = {int(r): levels[sums_mode] for r, levels in history_sums.items() if sums_mode and sums_mode in levels}
        lowest_seed = {int(r): levels["lowest_seed"] for r, levels in history_sums.items() if "lowest_seed" in levels}

        def target(setting, expected, historical, likely_enough=True):
            if setting == "calibrated":
                return round(expected)
            if setting == "at_least_history":
                return max(round(expected), round(historical or 0))
            return setting if likely_enough else 0
        quota = target(mode, expected_upsets, typical.get("64"))
        deep_target = target(deep_mode, expected_deep, history.get("deep_first_round_upsets"))
        cinderella_target = target(cinderella_mode, expected_cinderellas, history.get("double_digit_sweet_16"), expected_cinderellas >= 0.5)
        elite_eight_target = target(elite_eight_mode, expected_elite_eight, history.get("double_digit_elite_8"), expected_elite_eight >= 0.15)
        if quota is not None and deep_target:
            deep_target = min(deep_target, quota)
        if counts_weight and history.get("round_seed_counts"):
            _pick_by_seed_counts(nodes, seed_of, history["round_seed_counts"], counts_weight, lowest_seed)
            picked = bracket_counts(nodes, seed_of)
        elif sum_targets:
            _pick_by_round(nodes, p_win, seed_of, sum_targets, lowest_seed, top_seed_targets)
            picked = bracket_counts(nodes, seed_of)
        else:
            picked = _pick_with_targets(root, nodes, points, seed_of, quota, deep_target, cinderella_target, elite_eight_target)
        games, round_stats, watch = [], {}, []
        for number, node in enumerate(nodes, 1):
            a, b = (child["pick"] for child in node["children"])
            p = p_win(a, b)
            sides = [{**teams[a], "win_prob": round(p, 3)}, {**teams[b], "win_prob": round(1 - p, 3)}]
            choice = 0 if node["pick"] == a else 1
            game = {"id": f"projected-{number}", "teams": sides, "winner": sides[choice], "region": node["region"],
                    "round": node["round"], "slot": node["slot"], "gameid": None, "played": False,
                    "win_probability": round(p if choice == 0 else 1 - p, 3),
                    # The pick's chance of winning this slot in the real tournament, whoever it ends up facing.
                    "advance_probability": round(node["dist"][node["pick"]], 3)}
            if config.get("preseason_margin"):
                # Points the preseason term added to the pick's side of the margin (negative: it cut against them).
                swing = config["preseason_margin"](a, b)
                game["preseason_points"] = round(swing if choice == 0 else -swing, 2)
            stats = round_stats.setdefault(node["round"], {"round": node["round"], "games": 0, "expected_upsets": 0.0, "upsets_picked": 0,
                                                            "historical_average": typical.get(ROUND_KEYS[node["round"]] or "")})
            stats["games"] += 1
            seed_a, seed_b = sides[0].get("seed") or 0, sides[1].get("seed") or 0
            if seed_a != seed_b:
                worse = 0 if seed_a > seed_b else 1
                p_worse = p if worse == 0 else 1 - p
                game["upset"] = choice == worse
                stats["expected_upsets"] += p_worse
                stats["upsets_picked"] += choice == worse
                if node["round"] in (1, 2) and choice != worse and p_worse >= UPSET_WATCH_PROBABILITY:
                    watch.append({"round": node["round"], "region": node["region"], "underdog": sides[worse]["team"],
                                  "underdog_seed": sides[worse].get("seed"), "favorite": sides[1 - worse]["team"],
                                  "favorite_seed": sides[1 - worse].get("seed"), "underdog_win_prob": round(p_worse, 3)})
            games.append(game)
        quota_info = {"mode": "calibrated" if mode == "calibrated" else ("free" if mode is None else "fixed"), "first_round_target": quota,
                      "first_round_picked": picked[0], "expected_first_round_upsets": round(expected_upsets, 2),
                      "historical_first_round_average": typical.get("64"),
                      "deep_upsets": {"target": deep_target, "picked": picked[1], "expected": round(expected_deep, 2),
                                      "historical_average": history.get("deep_first_round_upsets")},
                      "cinderellas": {"target": cinderella_target, "picked": picked[2], "expected": round(expected_cinderellas, 2),
                                      "historical_average": history.get("double_digit_sweet_16"),
                                      "tournaments_with_one": history.get("tournaments_with_double_digit_sweet_16"), "tournaments": history.get("tournaments")},
                      "seed_sums": {"level": sums_mode, "rounds": [{"round": r, "target": sum_targets.get(r), "picked": picked[4].get(r),
                                                                    "historical": history_sums.get(str(r))} for r in range(1, 7)]},
                      "elite_eight_cinderellas": {"target": elite_eight_target, "picked": picked[3], "expected": round(expected_elite_eight, 2),
                                                  "historical_average": history.get("double_digit_elite_8"),
                                                  "tournaments_with_one": history.get("tournaments_with_double_digit_elite_8")}}
        return {"games": games, "champion": games[-1]["winner"],
                "expected_points": round(sum(points.get(node["round"], 0) * node["dist"][node["pick"]] for node in nodes), 1),
                "upset_quota": quota_info,
                "rounds": [{**stats, "expected_upsets": round(stats["expected_upsets"], 1)} for _, stats in sorted(round_stats.items())],
                "upset_watch": sorted(watch, key=lambda row: -row["underdog_win_prob"])}

    main_key = config["strategy"]
    main_settings = {**{key: BRACKET_STRATEGIES[main_key][key] for key in STRATEGY_SETTINGS},
                     **{key: uncertainty[key] for key in STRATEGY_SETTINGS if key in uncertainty}}
    custom = any(key in uncertainty for key in STRATEGY_SETTINGS)
    if custom and "seed_counts" not in uncertainty:
        main_settings["seed_counts"] = None      # a custom request for the older pick methods doesn't get the pillars too
    strategies = {}
    if config["strategies"]:
        for key, settings in BRACKET_STRATEGIES.items():
            if key != main_key or not custom:
                strategies[key] = {"key": key, "label": settings["label"], **pick(settings)}
    main = strategies.get(main_key) if not custom and main_key in strategies else pick(main_settings)
    # The tree holds the last strategy picked; the main bracket's games are already built, so nothing reads it after this.
    result["games"], result["champion"] = main["games"], main["champion"]
    if strategies:
        result["strategies"] = {key: {k: v for k, v in entry.items()} for key, entry in strategies.items()}
        result["strategy_order"] = list(strategies)
    result["uncertainty"] = {
        "method": "max_expected_points", "strategy": main_key if not custom else "custom", "round_points": {str(k): v for k, v in points.items()},
        "expected_points": main["expected_points"], "logistic_slope": calibration["logistic_slope"],
        "margin_sd_equivalent": round(1.702 / calibration["logistic_slope"], 1),
        "calibration_years": calibration.get("years", [])[:1] + calibration.get("years", [])[-1:],
        "calibration_games": calibration.get("games", 0), "backtest": calibration.get("backtest"),
        "preseason": calibration.get("preseason"), "ablation": calibration.get("ablation"), "upset_quota": main["upset_quota"],
        "rounds": main["rounds"], "upset_watch": main["upset_watch"],
        "first_round_history": [{"pairing": key, **{k: v for k, v in row.items() if k in ("games", "upsets", "raw_rate", "rate")}}
                                for key, row in sorted((calibration.get("pairings") or {}).items(), key=lambda kv: int(kv[0].split("-")[0]))]}
    result["odds"] = _title_odds(nodes, teams)
    # Path odds for teams placed into a projected team's slot: {"team": (slot_team, p_win(rival) function)}.
    if config.get("path_odds"):
        result["path_odds"] = {team: path_odds(root, slot, p) for team, (slot, p) in config["path_odds"].items()}
    return result


def _title_odds(nodes, teams):
    """Every team's exact chance to reach each round, from the solved bracket tree."""
    labels = {1: "second_round", 2: "sweet_16", 3: "elite_8", 4: "final_four", 5: "title_game", 6: "champion"}
    reach = {name: {} for name in teams}
    for node in nodes:
        for name, p in node["dist"].items():
            reach[name][node["round"]] = p
    odds = []
    for name, team in teams.items():
        entry = {"team": name, "seed": team.get("seed"), "region": team.get("region"), "conference": team.get("conference"),
                 "logo_url": team.get("logo_url"), "bid_type": team.get("bid_type")}
        entry.update({label: round(reach[name].get(round_number, 0.0), 4) for round_number, label in labels.items()})
        entry["opening_round"] = round(reach[name][0], 4) if 0 in reach[name] else None
        odds.append(entry)
    return sorted(odds, key=lambda row: (-row["champion"], -row["final_four"], row["seed"] or 99))
