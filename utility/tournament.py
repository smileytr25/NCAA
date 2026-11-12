"""Tournament metadata and point-in-time bracket simulation."""

import copy
import hashlib
import json
import math
import random
import re
from pathlib import Path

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
# Upset override settings: probability is expressed from 0 to 1.
UPSET_SETTINGS = {
    (1, 2): {"min_win_probability": 0, "max_point_deficit": 0},
    (1, 3): {"min_win_probability": 0, "max_point_deficit": 0},
    (1, 4): {"min_win_probability": 0.20, "max_point_deficit": 2},
    (1, 5): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (1, 6): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (1, 7): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (1, 8): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (1, 9): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (1, 10): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (1, 11): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (1, 12): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (1, 13): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (1, 14): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (1, 15): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (1, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (2, 3): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (2, 4): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (2, 5): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (2, 6): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (2, 7): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (2, 8): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (2, 9): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (2, 10): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (2, 11): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (2, 12): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (2, 13): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (2, 14): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (2, 15): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (2, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (3, 4): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (3, 5): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (3, 6): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (3, 7): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (3, 8): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (3, 9): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (3, 10): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (3, 11): {"min_win_probability": 0.2, "max_point_deficit": 3},
    (3, 12): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (3, 13): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (3, 14): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (3, 15): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (3, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (4, 5): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (4, 6): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (4, 7): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (4, 8): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (4, 9): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (4, 10): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (4, 11): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (4, 12): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (4, 13): {"min_win_probability": 0.15, "max_point_deficit": 4.0},
    (4, 14): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (4, 15): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (4, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (5, 6): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (5, 7): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (5, 8): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (5, 9): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (5, 10): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (5, 11): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (5, 12): {"min_win_probability": 0.30, "max_point_deficit": 6.0},
    (5, 13): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (5, 14): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (5, 15): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (5, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (6, 7): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (6, 8): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (6, 9): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (6, 10): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (6, 11): {"min_win_probability": 0.35, "max_point_deficit": 4.0},
    (6, 12): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (6, 13): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (6, 14): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (6, 15): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (6, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (7, 8): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (7, 9): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (7, 10): {"min_win_probability": 0.38, "max_point_deficit": 3.0},
    (7, 11): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (7, 12): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (7, 13): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (7, 14): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (7, 15): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (7, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (8, 9): {"min_win_probability": 0, "max_point_deficit": 0},
    (8, 10): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (8, 11): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (8, 12): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (8, 13): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (8, 14): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (8, 15): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (8, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (9, 10): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (9, 11): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (9, 12): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (9, 13): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (9, 14): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (9, 15): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (9, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (10, 11): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (10, 12): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (10, 13): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (10, 14): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (10, 15): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (10, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (11, 12): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (11, 13): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (11, 14): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (11, 15): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (11, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (12, 13): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (12, 14): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (12, 15): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (12, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (13, 14): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (13, 15): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (13, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (14, 15): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (14, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
    (15, 16): {"min_win_probability": 0.40, "max_point_deficit": 2.0},
}
# Largest projected LOSS (points) the lower seed may have and still advance.
# 0 requires a projected tie or win; 2 allows a projected loss by up to 2.

# Include settings in the cache key so tuning them regenerates saved brackets.
MODEL_VERSION = 'ensemble-v19-' + hashlib.sha256(repr(sorted(UPSET_SETTINGS.items())).encode()).hexdigest()[:16]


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
# Single games are noisy. A game's win probability comes from an ensemble margin
# (our opponent-adjusted model blended with KenPom, which backtests well on every
# tournament since 2008) pushed through a logistic curve fit to those games.
#
# Which upsets appear in the projected bracket is decided per seed pairing. Each
# pairing (round and seed gap) has a historical upset rate and a threshold: the
# win probability the underdog must reach. Picking every underdog that clears its
# threshold reproduces how often that pairing has actually been upset, and picks
# the games most likely to be those upsets. See modeling/tournament_history.py.

CALIBRATION_PATH = Path(__file__).resolve().parents[1] / "modeling" / "tournament_calibration.json"
ROUND_KEYS = {0: None, 1: "64", 2: "32", 3: "16", 4: "8", 5: "4", 6: "2"}
FALLBACK_CALIBRATION = {"logistic_slope": 0.16, "years": [], "games": 0, "typical_upsets_per_round": {}, "pairings": {},
                        "thresholds": {key: {str(g): 0.5 / (1 + 0.18 * (g - 1)) for g in range(1, 16)} for key in ROUND_KEYS.values() if key}}
DEFAULT_UNCERTAINTY = {"trials": 2000, "use_thresholds": True, "calibration": None,
                       # Thresholds drive the picks through the Elite Eight; the Final Four and title follow the model.
                       "upset_rounds": 4,
                       # Our own model is shrunk toward average until a team has played a fair number of games, so
                       # KenPom carries the margin early. The model's share grows to at most `model_weight_max`.
                       "model_weight_max": 0.5, "model_full_games": 30}


def load_calibration():
    try:
        return json.loads(CALIBRATION_PATH.read_text())
    except (OSError, ValueError):
        return FALLBACK_CALIBRATION


def _sigmoid(x):
    return 1 / (1 + math.exp(-x))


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


def upset_threshold(calibration, round_number, seed_gap, better=None, worse=None):
    """Win probability the worse seed needs to be picked, for a round and a seed pairing.

    A pairing with enough history has its own threshold; otherwise the round's threshold for that seed gap applies.
    """
    key = ROUND_KEYS.get(round_number)
    # A universal 40% floor suppresses plausible two-game Cinderella paths.
    # Allow competitive opening-weekend underdogs while requiring stronger
    # evidence for advancing beyond the Sweet 16. No seed receives a quota.
    floor = 0.35 if round_number == 1 else 0.35 if round_number == 2 else 0.40
    if key and better and worse:
        exact = ((calibration.get("pair_thresholds") or {}).get(key) or {}).get(f"{better}-{worse}")
        if exact is not None:
            return max(floor, min(0.5, exact))
    table = (calibration.get("thresholds") or {}).get(key) if key else None
    if not table or seed_gap < 1:
        return None
    # The model's own underdog (above 50%) is never overruled by history.
    return max(floor, min(0.5, table[str(min(seed_gap, 15))]))


def _unpack(prediction):
    """predict() returns (points_a, points_b[, margin_sd[, games[, kenpom_margin]]])."""
    values = tuple(prediction) + (None,) * (5 - len(tuple(prediction)))
    return values[:5]


def combined_upset_pick(underdog_probability, underdog_margin, better_seed=6, worse_seed=11):
    """Advance a probability favorite or an underdog meeting both settings.

    Margin is lower-seed points minus higher-seed points. Probability favorites
    advance normally; the settings control overrides against that probability.
    """
    settings = UPSET_SETTINGS[tuple(sorted((better_seed, worse_seed)))]
    return underdog_probability > 0.5 or (
        underdog_probability >= settings['min_win_probability']
        and underdog_margin >= -settings['max_point_deficit']
    )


def _enforce_range(entries, bounds, pair_limits=None):
    """Keep a round's upset picks within the fewest and most ever seen in a real tournament.

    Too many: drop the picks that clear their thresholds by the least. Too few:
    add the near-misses that came closest, if they are at least a plausible upset.
    """
    if not bounds:
        return
    low, high = 0, bounds[1]
    def upsets():
        return [e for e in entries if e["worse"] is not None and e["pick"] == e["worse"]]
    droppable = sorted((e for e in upsets() if e["threshold"] is not None and not e["forced"]), key=lambda e: e["excess"])
    while len(upsets()) > high and droppable:
        entry = droppable.pop(0)
        entry["pick"] = 1 - entry["worse"]
    near = sorted((e for e in entries if e["threshold"] is not None and e["worse"] is not None and e["pick"] != e["worse"]),
                  key=lambda e: -e["excess"])
    for entry in near:
        if len(upsets()) >= low:
            break
        p_worse = entry["p"] if entry["worse"] == 0 else 1 - entry["p"]
        if p_worse < 0.6 * entry["threshold"]:
            continue
        seeds = sorted(t.get("seed") or 0 for t in entry["teams"])
        pair = f"{seeds[0]}-{seeds[1]}"
        if pair_limits and pair in pair_limits:
            already = sum(1 for e in upsets() if sorted(t.get("seed") or 0 for t in e["teams"]) == seeds)
            if already >= pair_limits[pair][1]:
                continue                                  # adding one more would break the pairing's typical range
        entry["pick"] = entry["worse"]


def _binomial_limits(entries, rates, share=0.75):
    """Typical range of upsets for each pairing when a round has only a few games of it.

    With n games of a pairing and a historical upset rate r, a typical year has no more upsets than the smallest k
    with P(X <= k) >= share, and no fewer than the largest k with P(X >= k) >= share, for X ~ Binomial(n, r).
    Two 7-seeds beating two 2-seeds, or all three 11s beating 3s, falls outside that range.
    """
    counts = {}
    for entry in entries:
        if entry["worse"] is not None:
            seeds = sorted(t.get("seed") or 0 for t in entry["teams"])
            counts[f"{seeds[0]}-{seeds[1]}"] = counts.get(f"{seeds[0]}-{seeds[1]}", 0) + 1
    limits = {}
    for pair, n in counts.items():
        rate = rates.get(pair)
        if rate is None or n < 2:
            continue
        pmf = [math.comb(n, k) * rate ** k * (1 - rate) ** (n - k) for k in range(n + 1)]
        high = next(k for k in range(n + 1) if sum(pmf[:k + 1]) >= share)
        low = max(k for k in range(n + 1) if sum(pmf[k:]) >= share)
        limits[pair] = [low, high]
    return limits


def _enforce_pair_counts(entries, limits):
    """Keep each seed pairing's upsets within the range a tournament typically shows.

    A pairing has four games, one per region, and rating-based seeding makes them alike, so without this they
    would all clear the threshold together (every 11 beating every 6). Too many: drop the weakest cases.
    Too few: add the closest near-misses, if they are at least a plausible upset.
    """
    if not limits:
        return
    groups = {}
    for entry in entries:
        if entry["worse"] is not None:
            seeds = sorted(t.get("seed") or 0 for t in entry["teams"])
            groups.setdefault(f"{seeds[0]}-{seeds[1]}", []).append(entry)
    for key, (low, high) in limits.items():
        # Historical frequencies describe a population, not a requirement to
        # manufacture an upset in this particular bracket.
        low = 0
        games = groups.get(key, [])
        upsets = [e for e in games if e["pick"] == e["worse"]]
        droppable = sorted((e for e in upsets if e["threshold"] is not None and not e["forced"]), key=lambda e: e["excess"])
        while len(upsets) > high and droppable:
            entry = droppable.pop(0)
            entry["pick"] = 1 - entry["worse"]
            upsets.remove(entry)
        near = sorted((e for e in games if e["threshold"] is not None and e["pick"] != e["worse"]), key=lambda e: -e["excess"])
        for entry in near:
            if len(upsets) >= low:
                break
            p_worse = entry["p"] if entry["worse"] == 0 else 1 - entry["p"]
            if p_worse >= 0.6 * entry["threshold"]:
                entry["pick"] = entry["worse"]
                upsets.append(entry)


def _enforce_deep_runs(entries, limit):
    """Hold the number of double-digit seeds that advance to what nearly every real tournament has shown."""
    if limit is None:
        return
    def deep():
        return [e for e in entries if e["teams"][e["pick"]].get("seed", 0) >= 10]
    droppable = sorted((e for e in deep() if e["worse"] is not None and e["pick"] == e["worse"] and e["threshold"] is not None and not e["forced"]),
                       key=lambda e: e["excess"])
    while len(deep()) > limit and droppable:
        entry = droppable.pop(0)
        entry["pick"] = 1 - entry["worse"]


def simulate_projection(projection, predict, uncertainty=None):
    """Advance winners through the bracket on a fixed, pre-tournament snapshot.

    `predict(a, b)` returns (points_a, points_b[, margin_sd[, games[, kenpom_margin]]]).
    Without `uncertainty` the better-scoring team always wins. With it, every
    game has a win probability; the likelier team is picked unless the worse
    seed's probability clears the threshold for that seed pairing, in which case
    the upset is picked. Title odds come from a Monte Carlo run.
    """
    config = {**DEFAULT_UNCERTAINTY, **uncertainty} if uncertainty is not None else None
    calibration = (config["calibration"] or load_calibration()) if config else None
    result = copy.deepcopy(projection)
    result["games"] = []
    number = [0]
    round_stats = []
    cache = {}

    def prediction(a, b):
        key = (a["team"], b["team"])
        if key not in cache:
            cache[key] = _unpack(predict(a["team"], b["team"]))
        return cache[key]

    def probability(a, b):
        score_a, score_b, _, games, kenpom = prediction(a, b)
        return win_probability(score_a - score_b, kenpom, games, config)

    def play_round(round_number, matchups):
        """matchups: [(region, slot, [team_a, team_b])] -> winners in order."""
        entries = []
        for region, slot, teams in matchups:
            a, b = teams
            score_a, score_b, _, _, _ = prediction(a, b)
            entry = {"region": region, "slot": slot, "teams": teams, "scores": (score_a, score_b), "p": None, "worse": None,
                     "threshold": None, "pick": None, "forced": False, "excess": None}
            if config is None:
                entry["pick"] = max((0, 1), key=lambda i: ((score_a, score_b)[i], -(teams[i].get("net_rank") or 999)))
            else:
                p = entry["p"] = probability(a, b)
                entry["pick"] = 0 if p > 0.5 or (p == 0.5 and (a.get("selection_rank") or 999) <= (b.get("selection_rank") or 999)) else 1
                seed_a, seed_b = a.get("seed") or 0, b.get("seed") or 0
                if seed_a != seed_b:
                    worse = entry["worse"] = 0 if seed_a > seed_b else 1
                    p_worse = p if worse == 0 else 1 - p
                    threshold = entry["threshold"] = (upset_threshold(calibration, round_number, abs(seed_a - seed_b), min(seed_a, seed_b), max(seed_a, seed_b))
                                                      if config["use_thresholds"] and round_number <= config["upset_rounds"] else None)
                    margin_worse = (score_a - score_b) if worse == 0 else (score_b - score_a)
                    entry["pick"] = worse if combined_upset_pick(p_worse, margin_worse, min(seed_a, seed_b), max(seed_a, seed_b)) else 1 - worse
                    # Both signals now determine picks; historical quotas must
                    # never flip a matchup against their combined evidence.
                    entry["threshold"] = None
                    entry["forced"] = entry["pick"] == worse
            entries.append(entry)
        if config and config["use_thresholds"]:
            key = ROUND_KEYS.get(round_number)
            pair_limits = ((calibration.get("pair_count_limits") or {}).get(key) or
                           _binomial_limits(entries, ((calibration.get("pair_rates") or {}).get(key) or {})))
            _enforce_pair_counts(entries, pair_limits)
            _enforce_range(entries, (calibration.get("upset_range_per_round") or {}).get(key), pair_limits)
            _enforce_deep_runs(entries, (calibration.get("double_digit_limits") or {}).get(key))
        winners, upsets, expected = [], 0, 0.0
        for entry in entries:
            a, b = entry["teams"]
            number[0] += 1
            sides = [{**team, "score": round(float(score), 1)} for team, score in zip(entry["teams"], entry["scores"])]
            pick = entry["pick"]
            winner = sides[pick]
            game = {"id": f"projected-{number[0]}", "teams": sides, "winner": winner, "region": entry["region"],
                    "round": round_number, "slot": entry["slot"], "gameid": None, "played": False}
            if config:
                p = entry["p"]
                sides[0]["win_prob"], sides[1]["win_prob"] = round(p, 3), round(1 - p, 3)
                game["win_probability"] = round(p if pick == 0 else 1 - p, 3)
                if entry["worse"] is not None:
                    worse = entry["worse"]
                    expected += p if worse == 0 else 1 - p
                    game["upset"] = pick == worse
                    if pick == worse:
                        upsets += 1
                        if entry["threshold"] is not None:
                            game["upset_threshold"] = round(entry["threshold"], 3)
            result["games"].append(game)
            winners.append(winner)
        if config:
            typical = (calibration.get("typical_upsets_per_round") or {}).get(ROUND_KEYS.get(round_number) or "")
            round_stats.append({"round": round_number, "games": len(matchups), "expected_upsets": round(expected, 1),
                                "upsets_picked": upsets, "historical_average": typical})
        return winners

    names = [region["name"] for region in result["regions"]]
    slots = {name: {} for name in names}
    opening = []
    for region in result["regions"]:
        for game in region["games"]:
            for side in (game["top"], game["bottom"]):
                if side["play_in"]:
                    opening.append((region["name"], side["seed"], side["teams"]))
                else:
                    slots[region["name"]][side["seed"]] = side["teams"][0]
    if opening:
        for (region, seed, _), winner in zip(opening, play_round(0, opening)):
            slots[region][seed] = winner

    first = [(region["name"], index, [slots[region["name"]][game["top"]["seed"]], slots[region["name"]][game["bottom"]["seed"]]])
             for region in result["regions"] for index, game in enumerate(region["games"])]
    advancing = {name: [] for name in names}
    for (region, _, _), winner in zip(first, play_round(1, first)):
        advancing[region].append(winner)
    for round_number in (2, 3, 4):
        matchups = [(name, i // 2, advancing[name][i:i + 2]) for name in names for i in range(0, len(advancing[name]), 2)]
        advancing = {name: [] for name in names}
        for (region, _, _), winner in zip(matchups, play_round(round_number, matchups)):
            advancing[region].append(winner)
    champions = [advancing[name][0] for name in names]
    # Projected regions pair up for the national bracket; that pairing is an estimate.
    semis = [("National", i // 2, champions[i:i + 2]) for i in (0, 2)]
    finalists = play_round(5, semis)
    result["champion"] = play_round(6, [("National", 0, finalists)])[0]
    result["region_names"] = names
    if config:
        result["uncertainty"] = {
            "trials": config["trials"], "logistic_slope": calibration["logistic_slope"],
            "margin_sd_equivalent": round(1.702 / calibration["logistic_slope"], 1),
            "calibration_years": calibration.get("years", [])[:1] + calibration.get("years", [])[-1:],
            "calibration_games": calibration.get("games", 0), "backtest": calibration.get("backtest"), "rounds": round_stats,
            "second_round_thresholds": [{"pairing": pair, "rate": rate, "threshold": ((calibration.get("pair_thresholds") or {}).get("32") or {}).get(pair)}
                                        for pair, rate in sorted(((calibration.get("pair_rates") or {}).get("32") or {}).items(), key=lambda kv: tuple(map(int, kv[0].split("-"))))
                                        if pair in ("1-8", "1-9", "2-7", "2-10", "3-6", "3-11", "4-5", "4-12")],
            "first_round_thresholds": [{"pairing": key, **{k: v for k, v in row.items() if k in ("games", "upsets", "raw_rate", "rate", "pick_rate")},
                                        "threshold": ((calibration.get("pair_thresholds") or {}).get("64") or {}).get(key, row.get("threshold"))}
                                       for key, row in sorted((calibration.get("pairings") or {}).items(), key=lambda kv: int(kv[0].split("-")[0]))]}
        result["odds"] = _title_odds(result["regions"], probability, config)
    return result


def _title_odds(regions, probability, config, rng_seed=2027):
    """Monte Carlo advancement odds for every team in the projected field."""
    rng = random.Random(rng_seed)
    labels = ("second_round", "sweet_16", "elite_8", "final_four", "title_game", "champion")
    teams, counts, pair_cache = {}, {}, {}

    def p_win(a, b):
        key = (a["team"], b["team"])
        if key not in pair_cache:
            pair_cache[key] = probability(a, b)
            pair_cache[(b["team"], a["team"])] = 1 - pair_cache[key]
        return pair_cache[key]

    def play(a, b, stage):
        winner = a if rng.random() < p_win(a, b) else b
        if stage is not None:
            counts[winner["team"]][stage] += 1
        return winner

    opening_names = set()
    for region in regions:
        for game in region["games"]:
            for side in (game["top"], game["bottom"]):
                for team in side["teams"]:
                    teams[team["team"]] = team
                    counts[team["team"]] = [0] * 7
                    if side["play_in"]:
                        opening_names.add(team["team"])
    for _ in range(config["trials"]):
        champions = []
        for region in regions:
            slots = {}
            for game in region["games"]:
                for side in (game["top"], game["bottom"]):
                    if side["play_in"]:
                        slots[side["seed"]] = play(side["teams"][0], side["teams"][1], 6)
                    else:
                        slots[side["seed"]] = side["teams"][0]
            winners = [play(slots[game["top"]["seed"]], slots[game["bottom"]["seed"]], 0) for game in region["games"]]
            for stage in (1, 2, 3):
                winners = [play(winners[i], winners[i + 1], stage) for i in range(0, len(winners), 2)]
            champions.append(winners[0])
        finalists = [play(champions[0], champions[1], 4), play(champions[2], champions[3], 4)]
        play(finalists[0], finalists[1], 5)
    trials = config["trials"]
    odds = []
    for name, team in teams.items():
        row = counts[name]
        entry = {"team": name, "seed": team.get("seed"), "region": team.get("region"), "conference": team.get("conference"),
                 "logo_url": team.get("logo_url"), "bid_type": team.get("bid_type")}
        entry.update({label: round(row[i] / trials, 4) for i, label in enumerate(labels)})
        entry["opening_round"] = round(row[6] / trials, 4) if name in opening_names else None
        odds.append(entry)
    return sorted(odds, key=lambda row: (-row["champion"], -row["final_four"], row["seed"] or 99))
