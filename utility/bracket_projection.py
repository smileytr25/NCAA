"""Construct a projected NCAA tournament field and bracket.

The process follows the three phases the NCAA describes for its selection
committee ("Select, Seed, Place"), adapted to what the data can support:

1. Select: one automatic bid per conference, then the best remaining teams
   for the at-large bids with no limit per conference. Close bubble calls go to
   the team that won the head-to-head.
2. Seed: rank every team on one overall seed list (the "true seed" list). Teams
   take seed lines of four in list order. The lowest 12 automatic qualifiers
   and the 12 lowest at-large teams play the Opening Round, each against the
   team next to it on the list, on fixed lines (OPENING_LINES): 16 and 15 for
   automatic qualifiers, 12 and 11 for at-large teams.
3. Place: the S-curve spreads the strongest teams across the four regions,
   then conference-separation and rematch rules adjust placement. Teams first
   change regions on their own seed line (a search over every line's region
   orders); conference mates never meet in the first round. Only when no such
   arrangement meets the conference rules does a team leave its true line:
   Opening Round games first swap between their two lines (11 and 12, 15 and
   16), and as a last resort a team moves one seed line, rarely two.

Not modeled, because the data is not available: venue and geography (including
hosting and home-crowd rules), and the committee's judgment about injuries.
"""
import heapq
from itertools import combinations

import numpy as np

REGIONS = ("West", "East", "Midwest", "South")

# Opening Round games per category. The NCAA confirms 12 games for 76 teams (the
# 12 lowest automatic qualifiers in six games, the 12 lowest at-large teams in
# the other six); the First Four was the last four at-large and the four lowest
# automatic qualifiers.
OPENING_GAMES = {68: {"at-large": 2, "auto": 2}, 76: {"at-large": 6, "auto": 6}}
# Seed lines of the 76-team Opening Round (NCAA, May 2026, and the coverage of its bracket): four games on the 16 line
# and two on the 15 line among automatic qualifiers, four on the 12 line and two on the 11 line among at-large teams.
# {line: (kind, games)}; every other slot holds a team that goes straight to the round of 64. The 15- and 11-line
# winners meet the higher-rated 2 and 6 seeds.
OPENING_LINES = {76: {11: ("at-large", 2), 12: ("at-large", 4), 15: ("auto", 2), 16: ("auto", 4)}}

# First-round order in a region. Adjacent games feed the same second-round pod;
# pairs of pods meet in the Sweet 16 and the halves meet in the regional final.
BRACKET_ORDER = (1, 8, 5, 4, 6, 3, 7, 2)

SEED_LINE_MOVE_COST = {0: 0, 1: 150, 2: 900}
BALANCE_LIMIT = 6


def field_format(season):
    """The tournament format for a season such as '2026-27' (played in 2027)."""
    expanded = int(str(season)[:4]) >= 2026
    size = 76 if expanded else 68
    games = sum(OPENING_GAMES[size].values())
    return {"size": size, "auto_slots": 32 if expanded else None, "at_large_slots": 44 if expanded else None,
            "opening_round_games": games, "opening_round_teams": games * 2,
            "opening_round_name": "Opening Round" if expanded else "First Four"}


def meeting_round(seed_a, seed_b):
    """Earliest round two teams in one region can meet, given their seed lines."""
    pa = BRACKET_ORDER.index(min(seed_a, 17 - seed_a))
    pb = BRACKET_ORDER.index(min(seed_b, 17 - seed_b))
    if pa == pb:
        return 1
    if pa // 2 == pb // 2:
        return 2
    if pa // 4 == pb // 4:
        return 3
    return 4


def _rank_of(row):
    return row.get("selection_rank", row.get("net_rank") or 9999)


def _seed_key(row):
    """Order on the overall seed list: the seed-list model's score when the rankings carry one (higher is better),
    otherwise the selection order."""
    score = row.get("seed_score")
    return (-score, _rank_of(row)) if score is not None else (0, _rank_of(row))


def _h2h(results, a, b):
    record = (results or {}).get(frozenset((a, b)))
    return (record.get(a, 0) - record.get(b, 0)) if record else 0


def _bubble_head_to_head(candidates, cut, results, window=8, max_gap=3):
    """Committee tie-break: near the cut line, a team that beat its neighbor
    head-to-head moves ahead of it. Only adjacent, closely ranked teams swap."""
    if not results:
        return candidates
    order = list(candidates)
    low, high = max(0, cut - window), min(len(order) - 1, cut + window)
    for _ in range(window):
        swapped = False
        for i in range(low, high):
            a, b = order[i], order[i + 1]
            if _rank_of(b) - _rank_of(a) <= max_gap and _h2h(results, b["team"], a["team"]) > 0:
                a_rank, b_rank = _rank_of(a), _rank_of(b)
                order[i], order[i + 1] = b, a
                a["selection_rank"], b["selection_rank"] = b_rank, a_rank
                a["tiebreak"] = f'Behind {b["team"]} on the head-to-head'
                b["tiebreak"] = f'Ahead of {a["team"]} on the head-to-head'
                swapped = True
        if not swapped:
            break
    return order


def _pair_opening(teams, played):
    """Pair each team with its closest neighbor on the seed list.

    Deviations are allowed only to keep same-conference teams apart or to avoid
    a regular-season rematch, and each costs a little for every place it strays.
    """
    n = len(teams)
    if n == 0:
        return []

    def cost(i, j):
        total = (abs(i - j) - 1) * 25
        if teams[i].get("conference") and teams[i].get("conference") == teams[j].get("conference"):
            total += 5000
        if frozenset((teams[i]["team"], teams[j]["team"])) in played:
            total += 400
        return total

    best = [None, None]

    def search(remaining, pairs, total):
        if best[0] is not None and total >= best[0]:
            return
        if not remaining:
            best[0], best[1] = total, list(pairs)
            return
        first, rest = remaining[0], remaining[1:]
        for index, other in enumerate(rest):
            search(rest[:index] + rest[index + 1:], pairs + [(first, other)], total + cost(first, other))

    search(list(range(n)), [], 0)
    return [[teams[i], teams[j]] for i, j in best[1]]


def _place(entities, meetings, played, relaxed_conferences, last_four):
    """Assign every slot to a region, moving as little as the rules allow."""
    by_conference = {}
    for entity in entities:
        for team in entity["teams"]:
            by_conference.setdefault(team.get("conference"), []).append((team, entity))
    contested = {name: members for name, members in by_conference.items() if name and len(members) > 1}
    regions = list(REGIONS)

    def required_round(conference, a, b):
        count = (meetings or {}).get(frozenset((a, b)))
        count = 2 if count is None else count
        return 4 if count >= 3 else 3 if count == 2 else 2

    def evaluate():
        total, involved = 0.0, set()
        for entity in entities:
            distance = abs(entity["line"] - entity["true_line"])
            total += SEED_LINE_MOVE_COST.get(distance, 5000)
            total += 0.5 * (entity["region"] != entity["home_region"])
        sums = {region: 0 for region in regions}
        for entity in entities:
            sums[entity["region"]] += entity["true_line"]
        spread = max(sums.values()) - min(sums.values())
        if spread > BALANCE_LIMIT:
            total += 300 * (spread - BALANCE_LIMIT)
        for conference, members in contested.items():
            relaxed = conference in relaxed_conferences
            # A league's four best teams on the top four lines go to four different regions (a fifth may share one).
            top_four = {id(entity) for _, entity in sorted((m for m in members if m[1]["line"] <= 4),
                                                         key=lambda m: m[0]["seed_list"])[:4]}
            for (a, ea), (b, eb) in combinations(members, 2):
                if ea is eb or ea["region"] != eb["region"]:
                    continue
                reached = meeting_round(ea["line"], eb["line"])
                factor = 0.25 if reached > 1 and (relaxed or (a["team"] in last_four and b["team"] in last_four)) else 1.0
                need = required_round(conference, a["team"], b["team"])
                if reached < need:
                    total += factor * (1500 * (need - reached) + (3000 if reached == 1 else 0))
                    involved.update((id(ea), id(eb)))
                if id(ea) in top_four and id(eb) in top_four:
                    total += factor * 2500
                    involved.update((id(ea), id(eb)))
        if played:
            for ea, eb in combinations(entities, 2):
                if ea["region"] != eb["region"]:
                    continue
                reached = meeting_round(ea["line"], eb["line"])
                if reached > 2:
                    continue
                for a in ea["teams"]:
                    for b in eb["teams"]:
                        if a.get("conference") != b.get("conference") and frozenset((a["team"], b["team"])) in played:
                            total += 300 if reached == 1 else 80
                            involved.update((id(ea), id(eb)))
        return total, involved

    current, involved = evaluate()
    for _ in range(120):
        if current < 1 and not involved:
            break
        best_move, best_total = None, current - 1e-6
        for entity in entities:
            if id(entity) not in involved:
                continue
            for other in entities:
                if other is entity or abs(other["line"] - entity["line"]) > 2:
                    continue
                entity["line"], other["line"] = other["line"], entity["line"]
                entity["region"], other["region"] = other["region"], entity["region"]
                total, _ = evaluate()
                entity["line"], other["line"] = other["line"], entity["line"]
                entity["region"], other["region"] = other["region"], entity["region"]
                if total < best_total:
                    best_move, best_total = (entity, other), total
        if best_move is None:
            break
        a, b = best_move
        a["line"], b["line"] = b["line"], a["line"]
        a["region"], b["region"] = b["region"], a["region"]
        current, involved = evaluate()
    return current, involved


BEAM_WIDTH = 300
SEED_ORDER_COST = 40


def _region_assignment(entities, meetings, played, relaxed_conferences, last_four, pinned_lines):
    """Place every slot in a region, each on the line already set in its "line" (normally its true seed line).

    The committee resolves bracketing conflicts by moving teams to another region on the same line, and moves a
    team off its line only when no such arrangement satisfies the principles. Two-team swaps cannot find
    arrangements that need several regions to change at once, so this searches line by line (all 24 region orders
    of each line, keeping the best partial brackets). Costs: conference meeting and top-four separation rules
    (the hard principles), regular-season rematches, then distance from the S-curve.

    `pinned_lines` maps a line to (count, opposite line): that line's Opening Round games go to the regions of the
    best `count` teams on the opposite line. Returns (penalty for strict conference rules that remain, 0 when every
    one is satisfied; total cost).
    """
    from itertools import permutations
    regions = list(REGIONS)
    index = {id(entity): k for k, entity in enumerate(entities)}
    by_conference = {}
    for entity in entities:
        for team in entity["teams"]:
            by_conference.setdefault(team.get("conference"), []).append(entity)
    # A league's four best teams on the top four lines go to four different regions; a fifth may share one
    # (the committee's practice, e.g. the 2009-13 Big East and the 2025 SEC).
    top_four = {name: {id(entity) for entity in sorted((e for e in members if e["line"] <= 4),
                                                      key=lambda e: e["teams"][0]["seed_list"])[:4]}
                for name, members in by_conference.items() if name}

    def required_round(a, b):
        count = (meetings or {}).get(frozenset((a, b)))
        count = 2 if count is None else count
        return 4 if count >= 3 else 3 if count == 2 else 2

    # Cost of two slots sharing a region, split into conference rules and everything else.
    n = len(entities)
    rule_cost = [[0.0] * n for _ in range(n)]
    soft_cost = [[0.0] * n for _ in range(n)]
    for i, j in combinations(range(n), 2):
        ea, eb = entities[i], entities[j]
        reached = meeting_round(ea["line"], eb["line"])
        rule, soft = 0.0, 0.0
        for a in ea["teams"]:
            for b in eb["teams"]:
                conference = a.get("conference")
                if conference and conference == b.get("conference"):
                    # Leagues with nine or more teams, and pairs of last-four-in teams, cannot always be kept
                    # apart; their conflicts are still avoided where possible but never move a team off its line.
                    relaxed = conference in relaxed_conferences or (a["team"] in last_four and b["team"] in last_four)
                    cost = 0.0
                    need = required_round(a["team"], b["team"])
                    if reached < need:
                        cost += 1500 * (need - reached) + (3000 if reached == 1 else 0)
                    if id(ea) in top_four.get(conference, ()) and id(eb) in top_four.get(conference, ()):
                        cost += 2500
                    # Conference mates never meet in the first round, whatever the league's size.
                    if relaxed and reached > 1:
                        soft += 0.25 * cost
                    else:
                        rule += cost
                elif reached <= 2 and frozenset((a["team"], b["team"])) in played:
                    soft += 300 if reached == 1 else 80
        rule_cost[i][j] = rule_cost[j][i] = rule
        soft_cost[i][j] = soft_cost[j][i] = soft

    def drift(entity, region):
        # Leaving the S-curve matters most for the top seeds.
        line = entity["line"]
        return 0.0 if region == entity["home_region"] else 4.0 if line <= 4 else 2.0 if line <= 8 else 1.0

    lines = {}
    for entity in entities:
        lines.setdefault(entity["line"], []).append(entity)
    # A beam state: (total cost, conference-rule cost, {region: [slot indexes]}, {slot index: region}).
    rule_matrix = np.array(rule_cost)
    cost_matrix = rule_matrix + np.array(soft_cost)
    region_count = len(regions)
    # The beam, one row per partial bracket: total cost, strict-rule cost, each slot's region (-1 until placed),
    # and a region-by-slot membership mask.
    totals, rule_totals = np.zeros(1), np.zeros(1)
    placed, masks = np.full((1, n), -1), np.zeros((1, region_count, n))
    for line in sorted(lines):
        group = sorted(lines[line], key=lambda e: e["teams"][0]["seed_list"])
        slots = np.array([index[id(entity)] for entity in group])
        drifts = np.array([[drift(entity, region) for region in regions] for entity in group])
        orders = np.array(list(permutations(range(region_count), len(group))))
        positions = np.arange(len(group))
        # Each state's cost for each slot in each region (state x slot x region), then every order's cost at once.
        rule_of = np.einsum("srn,nk->skr", masks, rule_matrix[:, slots])
        cost_of = np.einsum("srn,nk->skr", masks, cost_matrix[:, slots]) + drifts
        add_rule = rule_of[:, positions, orders].sum(axis=2)
        add_cost = cost_of[:, positions, orders].sum(axis=2)
        candidate_cost = totals[:, None] + add_cost
        pin = pinned_lines.get(line)
        if pin and len([e for e in group if e["play_in"]]) == pin[0]:
            # The pinned line's Opening Round games go to the regions of the best teams on the opposite line.
            play_in = [position for position, entity in enumerate(group) if entity["play_in"]]
            pinned = [index[id(e)] for e in sorted(lines.get(pin[1], []), key=lambda e: e["teams"][0]["seed_list"])[:pin[0]]]
            for row in range(len(totals)):
                allowed = {int(placed[row, k]) for k in pinned}
                for column, order in enumerate(orders):
                    if {int(order[p]) for p in play_in} != allowed:
                        candidate_cost[row, column] = np.inf
        flat = candidate_cost.ravel()
        keep = min(BEAM_WIDTH, int(np.isfinite(flat).sum()))
        chosen = np.argpartition(flat, keep - 1)[:keep] if keep < flat.size else np.arange(flat.size)
        chosen = chosen[np.lexsort((chosen, flat[chosen]))]
        rows, columns = np.divmod(chosen, len(orders))
        totals = flat[chosen]
        rule_totals = rule_totals[rows] + add_rule[rows, columns]
        placed, masks = placed[rows].copy(), masks[rows].copy()
        for position, k in enumerate(slots):
            regions_now = orders[columns, position]
            placed[:, k] = regions_now
            masks[np.arange(len(rows)), regions_now, k] = 1.0
    for k, entity in enumerate(entities):
        entity["region"] = regions[int(placed[0, k])]
    return float(rule_totals[0]), float(totals[0])

def _opening_splits(entities, pinned_lines):
    """Ways to choose which Opening Round games sit on a pinned line (11 or 15) and which on the line below.

    The first split is the true one; the rest follow, fewest games off their true line first. Each item is
    (games moved, {id(entity): line})."""
    options = []
    for line, (count, _) in sorted(pinned_lines.items()):
        pool = sorted((e for e in entities if e["play_in"] and e["true_line"] in (line, line + 1)),
                      key=lambda e: e["teams"][0]["seed_list"])
        splits = []
        for upper in combinations(pool, count):
            chosen = {id(e) for e in upper}
            split = {id(e): line if id(e) in chosen else line + 1 for e in pool}
            moves = sum(split[id(e)] != e["true_line"] for e in pool)
            splits.append((moves, [e["teams"][0]["seed_list"] for e in upper], split))
        options.append([(moves, split) for moves, _, split in sorted(splits, key=lambda item: (item[0], item[1]))])
    return options


def build_projection(rankings, recorded_winners, size=68, context=None):
    """Select, seed, and place a field.

    `context` may carry schedule and results data (all optional):
      meetings: {frozenset({a, b}): games scheduled between the teams}
      played:   {frozenset({a, b})} pairs that already played this season
      results:  {frozenset({a, b}): {team: wins}} head-to-head results
    """
    context = context or {}
    meetings, played, results = context.get("meetings"), context.get("played") or set(), context.get("results")
    games = OPENING_GAMES[size]
    auto_cap = 32 if size == 76 else None

    ranked = sorted((dict(row) for row in rankings), key=_rank_of)
    by_conference = {}
    for team in ranked:
        if team.get("conference"):
            by_conference.setdefault(team["conference"], []).append(team)

    # Phase 1: automatic qualifiers.
    automatic, proxy_conferences = [], []
    for conference, candidates in by_conference.items():
        winner = recorded_winners.get(conference)
        selected = next((row for row in candidates if row["team"] == winner), None)
        if selected is None:
            selected = candidates[0]
            proxy_conferences.append(conference)
        basis = selected.get("ranking_basis") or selected.get("ranking_source", "NET")
        automatic.append({**selected, "bid_type": "auto", "bid_source": "recorded" if winner == selected["team"] else f"{basis} leader proxy"})
    if auto_cap and len(automatic) > auto_cap:
        # A winner already crowned always keeps its bid; leaders fill the rest.
        automatic.sort(key=lambda team: (team["bid_source"] != "recorded", _rank_of(team)))
        automatic = automatic[:auto_cap]

    # Phase 1: at-large bids, with no limit per conference.
    auto_names = {team["team"] for team in automatic}
    slots = size - len(automatic)
    pool = [team for team in ranked if team["team"] not in auto_names]
    pool = _bubble_head_to_head(pool, slots, results)
    at_large = [{**team, "bid_type": "at-large", "bid_source": f'{team.get("ranking_basis") or team.get("ranking_source", "NET")} position'}
                for team in pool[:slots]]
    field = sorted(automatic + at_large, key=_seed_key)
    if len(field) != size:
        raise ValueError(f"The available ranking inputs do not contain enough teams for a {size}-team field")

    # Phase 2: the overall seed list, strongest to weakest.
    for position, team in enumerate(field, 1):
        team["seed_list"] = position

    # The lowest-seeded automatic qualifiers and the lowest-seeded at-large teams
    # play the Opening Round, each against its neighbor on the list.
    opening = {}
    for kind, group in (("at-large", at_large), ("auto", automatic)):
        count = games[kind] * 2
        opening[kind] = sorted(group, key=_seed_key)[-count:]
    opening_games = []
    for kind in ("at-large", "auto"):
        opening_games.extend(_pair_opening(opening[kind], played))

    # Seed lines: walk the list; every direct team and every Opening Round game
    # takes one of the four slots on the current line.
    entity_of = {}
    for pair in opening_games:
        entity = {"teams": sorted(pair, key=_seed_key), "play_in": True, "true_line": None,
                  "kind": pair[0].get("bid_type")}
        for team in pair:
            entity_of[team["team"]] = entity
    entities = []
    if size in OPENING_LINES:
        # Fixed lines: Opening Round games sit on their lines (better games on the higher line), and direct teams
        # fill the remaining slots in seed-list order.
        games_by_kind = {}
        for entity in {id(e): e for e in entity_of.values()}.values():
            games_by_kind.setdefault(entity["kind"], []).append(entity)
        for group in games_by_kind.values():
            group.sort(key=lambda e: e["teams"][0]["seed_list"])
        direct = iter(team for team in field if team["team"] not in entity_of)
        for line in range(1, 17):
            kind, count = OPENING_LINES[size].get(line, (None, 0))
            for _ in range(count):
                entity = games_by_kind[kind].pop(0)
                entity["true_line"] = line
                entities.append(entity)
            for _ in range(4 - count):
                team = next(direct)
                entity = entity_of[team["team"]] = {"teams": [team], "play_in": False, "true_line": line}
                entities.append(entity)
    else:
        line, used = 1, 0
        for team in field:
            entity = entity_of.get(team["team"])
            if entity is None:
                entity = entity_of[team["team"]] = {"teams": [team], "play_in": False, "true_line": None}
            if entity["true_line"] is None:
                entity["true_line"] = min(line, 16)
                entities.append(entity)
                used += 1
                if used == 4:
                    line, used = line + 1, 0

    # Phase 3: S-curve across the four regions, then adjust for the principles.
    by_line = {}
    for entity in entities:
        by_line.setdefault(entity["true_line"], []).append(entity)
    for seed, group in sorted(by_line.items()):
        order = REGIONS if seed % 2 else REGIONS[::-1]
        group = sorted(group, key=lambda e: e["teams"][0]["seed_list"])
        partial = size in OPENING_LINES and 0 < sum(e["play_in"] for e in group) < len(group)
        if partial:
            # Lines with some Opening Round games (11 and 15): the games go to the regions of the higher-rated
            # teams on the opposing line (the best 6 and 2 seeds), the direct teams to the others.
            opposite = sorted((e for e in entities if e.get("line") == 17 - seed), key=lambda e: e["teams"][0]["seed_list"])
            order = [e["region"] for e in opposite] or list(order)
            group = [e for e in group if e["play_in"]] + [e for e in group if not e["play_in"]]
        for region, entity in zip(order, group):
            entity["line"], entity["region"], entity["home_region"] = seed, region, region
    conference_sizes = {}
    for team in field:
        conference_sizes[team.get("conference")] = conference_sizes.get(team.get("conference"), 0) + 1
    relaxed = {name for name, count in conference_sizes.items() if count >= 9}
    last_four = {team["team"] for team in sorted(at_large, key=_rank_of)[-4:]}
    # Regions first, every team on its true line; a team leaves its line only if no arrangement meets the principles.
    pinned = {line: (count, 17 - line) for line, (_, count) in OPENING_LINES.get(size, {}).items()
              if 0 < count < 4}
    for entity in entities:
        entity["line"] = entity["true_line"]

    def attempt():
        rules, total = _region_assignment(entities, meetings, played, relaxed, last_four, pinned)
        moves = sum(entity["line"] != entity["true_line"] for entity in entities)
        # Among equal numbers of moves, keep the seed list's order: each pair left out of order costs a little.
        inversions = sum(1 for a, b in combinations(entities, 2)
                         if (a["teams"][0]["seed_list"] - b["teams"][0]["seed_list"]) * (a["line"] - b["line"]) < 0)
        cost = total + SEED_LINE_MOVE_COST[1] * moves + SEED_ORDER_COST * inversions
        return (rules, cost), {id(e): (e["line"], e["region"]) for e in entities}

    best = attempt()
    # When a strict rule still fails, try moving Opening Round games between their two lines (11 and 12, 15 and 16)
    # before anything else: one at-large or automatic-bid game a line from its true seed is the smallest change.
    for splits in _opening_splits(entities, pinned):
        if best[0][0] == 0:
            break
        chosen = {key: line for key, (line, _) in best[1].items()}
        settled = None
        for moves, split in splits[1:]:
            # Once a split meets every rule, splits that move more games cannot be the smallest change.
            if settled is not None and moves > settled:
                break
            for entity in entities:
                entity["line"] = split.get(id(entity), chosen[id(entity)])
            result = attempt()
            if result[0] < best[0]:
                best = result
            if result[0][0] == 0 and settled is None:
                settled = moves
    for entity in entities:
        entity["line"], entity["region"] = best[1][id(entity)]
    unresolved = set()
    if best[0][0] > 0:
        penalty, unresolved = _place(entities, meetings, played, relaxed, last_four)

    moved = []
    region_slots = {region: {} for region in REGIONS}
    first_four = []
    for entity in entities:
        for team in entity["teams"]:
            team["true_seed"] = entity["true_line"]
            team["seed"] = entity["line"]
            team["region"] = entity["region"]
            if entity["line"] != entity["true_line"]:
                moved.append({"team": team["team"], "true_seed": entity["true_line"], "seed": entity["line"]})
        region_slots[entity["region"]][entity["line"]] = {"seed": entity["line"], "teams": entity["teams"], "play_in": entity["play_in"]}
        if entity["play_in"]:
            first_four.append({"seed": entity["line"], "region": entity["region"], "teams": entity["teams"]})
    first_four.sort(key=lambda game: (game["seed"], REGIONS.index(game["region"])))

    regions = []
    for region in REGIONS:
        regions.append({"name": region, "games": [{"top": region_slots[region][seed], "bottom": region_slots[region][17 - seed]}
                                                   for seed in BRACKET_ORDER]})

    selected = {team["team"] for team in field}
    last_in = sorted(at_large, key=_rank_of)[-4:]
    next_out = [team for team in pool if team["team"] not in selected][:8]
    basis = ranked[0].get("ranking_basis") if ranked else None
    if not basis:
        basis = "NET" if ranked and ranked[0].get("ranking_source") != "composite" else "composite blend"
    name = "Opening Round" if size == 76 else "First Four"
    fmt = {"size": size, "auto_slots": len(automatic), "at_large_slots": len(at_large),
           "opening_round_games": len(first_four), "opening_round_teams": len(first_four) * 2,
           "opening_round_name": name}
    totals = {region: sum(entity["true_line"] for entity in entities if entity["region"] == region) for region in REGIONS}
    return {
        "through_date": ranked[0]["through_date"],
        "field": field,
        "regions": regions,
        "first_four": first_four,
        "last_four_in": last_in,
        "first_four_out": next_out[:4],
        "next_four_out": next_out[4:8],
        "format": fmt,
        "auto_count": len(automatic),
        "at_large_count": len(at_large),
        "proxy_count": len(proxy_conferences),
        "placement": {"moved": sorted(moved, key=lambda m: m["true_seed"]), "region_totals": totals,
                      "balance_spread": max(totals.values()) - min(totals.values()),
                      "unresolved_conflicts": len(unresolved),
                      "head_to_head_calls": [team["team"] for team in field + next_out if team.get("tiebreak")]},
        "method": (f"{basis} order. {len(automatic)} automatic bids: one per conference, to the recorded tournament champion when known "
                   f"or to that league's best-ranked team otherwise. {len(at_large)} at-large bids go to the highest-ranked remaining teams, "
                   f"with no limit per conference and close calls settled head-to-head. All {size} teams are ranked on one seed list"
                   + (" (a model of the committee's seed lists 2019-2026: wins above bubble, strength of record, quality rank, "
                      "Quadrant 1 and 1-2 wins, and whether the bid is automatic)" if any(t.get("seed_score") is not None for t in field) else "")
                   + f" and take seed lines of four in list order. The {len(first_four) * 2} lowest-seeded teams ({len(first_four)} {name} games) are paired with their neighbor on the list. "
                   "Regions follow the S-curve, adjusted so same-conference teams meet as late as their number of meetings requires, "
                   "regions stay balanced, and regular-season rematches are avoided. Teams change regions on their own seed line to satisfy those rules "
                   "and move off it (by a line, rarely two) only when no arrangement can. "
                   "Seeding and regions are an estimate."),
    }
