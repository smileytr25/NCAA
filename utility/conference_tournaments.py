"""Conference tournament formats, simulation and projected brackets.

Formats are the ones each league used in March 2026 (Wikipedia's 2026 tournament pages, read Nov 2026), applied to
2026-27 membership. Three shapes cover every league:

- "standard": top seeds get byes until eight (or four) teams remain; the rest play in.
- "stepladder": the top two enter at the semifinals, the next two at the quarterfinals, two more each round before.
- "tiers": how many seeds enter in each round, worst first (the SEC's 8-4-4: seeds 9-16, then 5-8, then 1-4).

In every round the slots still alive pair best against worst by their bracket position (9v16, then 8 vs the 9/16
winner, then 1 vs the 8/9/16 winner), which is how every fixed bracket here is drawn. `pairs` overrides a round's
pairing where a league differs (Big Sky, SWAC), and `reseed` re-pairs by actual seed once all teams have entered
(the bottom teams play down to a power of two first, as the Horizon does). Campus rounds give the better seed home
court. When a league's 2026-27 size no longer matches its 2026 format, a standard bracket of its size is used.
"""
import math

import numpy as np

SOURCE = "March 2026 conference tournament formats (Wikipedia's 2026 tournament pages, read Nov 2026)"
ALL_ROUNDS = 99

FORMATS = {
    "ACC": {"tiers": [6, 5, 4], "qualifiers": 15, "site": "Charlotte"},
    "America East": {"type": "standard", "qualifiers": 8, "reseed": True, "campus_rounds": ALL_ROUNDS, "site": "higher seeds' campuses"},
    "American": {"type": "stepladder", "qualifiers": 10, "site": "Birmingham"},
    "ASUN": {"type": "standard", "site": "Jacksonville"},
    "Atlantic 10": {"tiers": [4, 6, 4], "site": "Pittsburgh"},
    "Big 12": {"tiers": [8, 4, 4], "site": "Kansas City"},
    "Big East": {"type": "standard", "site": "Madison Square Garden"},
    "Big Sky": {"tiers": [4, 6], "pairs": {0: [(7, 8), (9, 10)]}, "site": "Boise"},
    "Big South": {"type": "standard", "site": "Johnson City"},
    "Big Ten": {"tiers": [4, 6, 4, 4], "site": "Chicago"},
    "Big West": {"type": "stepladder", "qualifiers": 8, "site": "Henderson"},
    "CAA": {"tiers": [2, 7, 4], "site": "Washington"},
    "CUSA": {"type": "standard", "qualifiers": 10, "site": "Huntsville"},
    "Horizon": {"tiers": [2, 9], "reseed": True, "campus_rounds": 2, "site": "campus sites, then Indianapolis"},
    "Ivy League": {"type": "standard", "qualifiers": 4, "site": "one host campus"},
    "Metro": {"type": "standard", "qualifiers": 10, "site": "Atlantic City"},
    "MAC": {"type": "standard", "qualifiers": 8, "site": "Cleveland"},
    "MEAC": {"type": "standard", "site": "Norfolk"},
    "MVC": {"type": "standard", "site": "St. Louis", "note": "the league said 2026 was the last year of this bracket"},
    "Mountain West": {"type": "standard", "site": "Las Vegas"},
    "NEC": {"type": "standard", "qualifiers": 8, "reseed": True, "campus_rounds": ALL_ROUNDS, "site": "higher seeds' campuses"},
    "OVC": {"type": "stepladder", "qualifiers": 8, "site": "Evansville"},
    "Pac 12": {"type": "standard", "site": "Las Vegas", "note": "format for the re-formed league not yet announced"},
    "Patriot League": {"type": "standard", "campus_rounds": ALL_ROUNDS, "site": "higher seeds' campuses"},
    "SEC": {"tiers": [8, 4, 4], "site": "Nashville"},
    "Southern": {"type": "standard", "site": "Asheville"},
    "Southland": {"type": "stepladder", "qualifiers": 8, "site": "Lake Charles"},
    "SWAC": {"tiers": [4, 2, 6], "pairs": {1: [(7, 9), (8, 10)]}, "site": "College Park, Ga."},
    "Summit": {"type": "standard", "site": "Sioux Falls"},
    "Sun Belt": {"type": "stepladder", "site": "Pensacola"},
    "UAC": {"type": "stepladder", "site": "Allen, Texas", "note": "2026 WAC format; the renamed league has not announced one"},
    "WCC": {"type": "stepladder", "site": "Las Vegas"},
}


def _standard_tiers(n):
    """Byes for the top seeds until a power of two remains: 11 teams -> seeds 6-11 play in, 1-5 wait."""
    power = 1 << int(math.log2(n))
    return [n] if n == power else [2 * (n - power), n - 2 * (n - power)]


def _stepladder_tiers(n):
    """Two seeds enter per round from the top (1-2 at the semifinals); the rest play the first round."""
    top, left = [], n
    while left > 4:
        top.append(2)
        left -= 2
    first = [left] if left % 2 == 0 else [left - 1]
    if left % 2:
        top[-1] += 1
    return first + top[::-1]


def plan(conference, members):
    """The bracket plan for a league with `members` teams: qualifiers, entrants per round, pairing rules, sites."""
    spec = FORMATS.get(conference, {"type": "standard", "site": "not stated", "note": "format not found; standard bracket assumed"})
    qualifiers = min(members, spec.get("qualifiers", members))
    kind = spec.get("type", "tiers")
    fallback = False
    if kind == "tiers":
        tiers = list(spec["tiers"])
        if sum(tiers) != qualifiers:
            tiers, kind, fallback = _standard_tiers(qualifiers), "standard", True
    elif kind == "stepladder":
        tiers = _stepladder_tiers(qualifiers)
    else:
        tiers = _standard_tiers(qualifiers)
    return {"conference": conference, "qualifiers": qualifiers, "members": members, "type": kind, "tiers": tiers,
            "pairs": {} if fallback else spec.get("pairs", {}), "reseed": spec.get("reseed", False),
            "campus_rounds": spec.get("campus_rounds", 0), "site": spec.get("site"), "fallback": fallback, "note": spec.get("note")}


def _entrants(plan_, round_index):
    """Seeds entering in a round (tiers are listed worst first)."""
    n, tiers = plan_["qualifiers"], plan_["tiers"]
    if round_index >= len(tiers):
        return []
    high = n - sum(tiers[:round_index])
    return list(range(high - tiers[round_index] + 1, high + 1))


def _pairing(keys, round_index, plan_):
    """Which alive positions play this round: [(i, j)] by position in `keys` (sorted ascending), plus byes."""
    explicit = plan_["pairs"].get(round_index)
    if explicit:
        where = {k: i for i, k in enumerate(keys)}
        games = [(where[a], where[b]) for a, b in explicit]
        busy = {i for g in games for i in g}
        return games, [i for i in range(len(keys)) if i not in busy]
    c = len(keys)
    if round_index < len(plan_["tiers"]) or c & (c - 1) == 0:
        playing = list(range(c)) if c % 2 == 0 else list(range(1, c))
    else:
        power = 1 << int(math.log2(c))
        playing = list(range(c - 2 * (c - power), c))
    games = [(playing[k], playing[-1 - k]) for k in range(len(playing) // 2)]
    busy = {i for g in games for i in g}
    return games, [i for i in range(c) if i not in busy]


def round_names(count):
    names = ["Championship", "Semifinals", "Quarterfinals"]
    return [names[count - 1 - r] if count - 1 - r < len(names) else f"Round {r + 1}" for r in range(count)]


def simulate(plan_, seeded, strength, rng, slope, home_court):
    """Champions over simulations. seeded: [sims, qualifiers] team indices in seed order; strength: [sims, teams]."""
    sims = seeded.shape[0]
    rows = np.arange(sims)[:, None]
    team = np.empty((sims, 0), dtype=int)
    virtual = np.empty((sims, 0), dtype=int)
    actual = np.empty((sims, 0), dtype=int)
    r = 0
    while True:
        new = _entrants(plan_, r)
        if new:
            team = np.c_[team, seeded[:, [s - 1 for s in new]]]
            virtual = np.c_[virtual, np.tile(new, (sims, 1))]
            actual = np.c_[actual, np.tile(new, (sims, 1))]
        if team.shape[1] == 1 and r >= len(plan_["tiers"]):
            return team[:, 0]
        reseeded = plan_["reseed"] and r >= len(plan_["tiers"])
        order = np.argsort(actual if reseeded else virtual, axis=1, kind="stable")
        team, virtual, actual = (np.take_along_axis(a, order, axis=1) for a in (team, virtual, actual))
        games, byes = _pairing(list(virtual[0]) if not reseeded else list(range(team.shape[1])), r, plan_)
        if games:
            a = np.array([g[0] for g in games]); b = np.array([g[1] for g in games])
            ta, tb = team[:, a], team[:, b]
            edge = (strength[rows, ta] - strength[rows, tb]) * 0.68
            if r < plan_["campus_rounds"]:
                edge = edge + np.where(actual[:, a] < actual[:, b], home_court, -home_court)
            win = rng.random(ta.shape) < 1 / (1 + np.exp(-slope * edge))
            winners = np.where(win, ta, tb)
            team = np.c_[team[:, byes], winners]
            virtual = np.c_[virtual[:, byes], np.minimum(virtual[:, a], virtual[:, b])]
            actual = np.c_[actual[:, byes], np.where(win, actual[:, a], actual[:, b])]
        r += 1


def project(plan_, seeds, p_win, champion=None):
    """The most likely bracket, round by round, with `champion` (if given and seeded) winning every game it plays.

    seeds: team names in seed order. p_win(a, b, home) -> chance a beats b (home: 1 if a hosts, -1 if b, 0 neutral).
    Returns [{"name", "games": [{"teams": [(seed, team), (seed, team)], "winner", "win_prob", "campus"}]}].
    """
    alive = []                                          # (virtual seed, actual seed, team)
    rounds, r = [], 0
    while True:
        alive += [(s, s, seeds[s - 1]) for s in _entrants(plan_, r)]
        if len(alive) == 1 and r >= len(plan_["tiers"]):
            break
        reseeded = plan_["reseed"] and r >= len(plan_["tiers"])
        alive.sort(key=lambda slot: slot[1] if reseeded else slot[0])
        games, byes = _pairing([slot[0] for slot in alive] if not reseeded else list(range(len(alive))), r, plan_)
        played, winners = [], []
        for i, j in games:
            a, b = alive[i], alive[j]
            campus = r < plan_["campus_rounds"]
            home = (1 if a[1] < b[1] else -1) if campus else 0
            p = p_win(a[2], b[2], home)
            a_wins = a[2] == champion or (b[2] != champion and p >= 0.5)
            win, prob = (a, p) if a_wins else (b, 1 - p)
            played.append({"teams": [(a[1], a[2]), (b[1], b[2])], "winner": win[2], "win_prob": prob, "campus": campus})
            winners.append((min(a[0], b[0]), win[1], win[2]))
        rounds.append({"games": played})
        alive = [alive[i] for i in byes] + winners
        r += 1
    for name, round_ in zip(round_names(len(rounds)), rounds):
        round_["name"] = name
    return rounds
