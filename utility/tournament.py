"""Tournament metadata and point-in-time bracket simulation."""

import copy
import re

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
MODEL_VERSION = "opponent-adjusted-v2"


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


def simulate_projection(projection, predict):
    """Advance winners on a fixed, pre-tournament model snapshot."""
    result = copy.deepcopy(projection)
    result["games"] = []
    number = 0

    def play(teams, region, round_number, slot):
        nonlocal number
        number += 1
        scores = predict(teams[0]["team"], teams[1]["team"])
        sides = [{**team, "score": round(float(score), 1)} for team, score in zip(teams, scores)]
        winner = max(sides, key=lambda team: (team["score"], -(team.get("net_rank") or 999)))
        game = {"id": f"projected-{number}", "teams": sides, "winner": winner, "region": region,
                "round": round_number, "slot": slot, "gameid": None, "played": False}
        result["games"].append(game)
        return winner

    regional_winners = []
    for region in result["regions"]:
        slots = {}
        for game in region["games"]:
            for side in (game["top"], game["bottom"]):
                slots[side["seed"]] = play(side["teams"], region["name"], 0, side["seed"]) if side["play_in"] else side["teams"][0]
        advancing = [play([slots[game["top"]["seed"]], slots[game["bottom"]["seed"]]], region["name"], 1, slot)
                     for slot, game in enumerate(region["games"])]
        for round_number in (2, 3, 4):
            advancing = [play(advancing[i:i + 2], region["name"], round_number, i // 2) for i in range(0, len(advancing), 2)]
        regional_winners.append(advancing[0])
    # These are projected regions; their national pairing is an explicit estimate.
    finalists = [play(regional_winners[i:i + 2], "National", 5, i // 2) for i in (0, 2)]
    result["champion"] = play(finalists, "National", 6, 0)
    result["region_names"] = [region["name"] for region in result["regions"]]
    return result
