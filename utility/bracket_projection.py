"""Construct a transparent 68-team projected field from the latest NET snapshot."""

REGIONS = ("West", "East", "Midwest", "South")


def build_projection(rankings, recorded_winners):
    ranked = sorted(rankings, key=lambda row: row["net_rank"])
    by_conference = {}
    for team in ranked:
        if team.get("conference"):
            by_conference.setdefault(team["conference"], []).append(team)

    automatic = []
    proxy_conferences = []
    for conference, candidates in by_conference.items():
        winner = recorded_winners.get(conference)
        selected = next((row for row in candidates if row["team"] == winner), None)
        if selected is None:
            selected = candidates[0]
            proxy_conferences.append(conference)
        automatic.append({**selected, "bid_type": "auto", "bid_source": "recorded" if winner == selected["team"] else "NET leader proxy"})

    auto_names = {team["team"] for team in automatic}
    at_large = [{**team, "bid_type": "at-large", "bid_source": "NET position"}
                for team in ranked if team["team"] not in auto_names][:68 - len(automatic)]
    field = sorted(automatic + at_large, key=lambda row: row["net_rank"])
    if len(field) != 68:
        raise ValueError("The latest NET snapshot does not contain enough teams for a 68-team field")

    play_in_at_large = sorted(at_large, key=lambda row: row["net_rank"])[-4:]
    play_in_auto = sorted(automatic, key=lambda row: row["net_rank"])[-4:]
    play_in_names = {team["team"] for team in play_in_at_large + play_in_auto}
    direct = [team for team in field if team["team"] not in play_in_names]
    direct_slots = {}
    cursor = 0
    for seed in range(1, 17):
        count = 2 if seed in (11, 16) else 4
        direct_slots[seed] = direct[cursor:cursor + count]
        for team in direct_slots[seed]:
            team["seed"] = seed
        cursor += count

    region_slots = {region: {} for region in REGIONS}
    first_four = []
    for seed in range(1, 17):
        order = REGIONS if seed % 2 else REGIONS[::-1]
        slots = [[team] for team in direct_slots[seed]]
        if seed in (11, 16):
            play_in = play_in_at_large if seed == 11 else play_in_auto
            for team in play_in:
                team["seed"] = seed
            slots.extend(([play_in[0], play_in[3]], [play_in[1], play_in[2]]))
        for region, teams in zip(order, slots):
            region_slots[region][seed] = {"seed": seed, "teams": teams, "play_in": len(teams) == 2}
            if len(teams) == 2:
                first_four.append({"seed": seed, "region": region, "teams": teams})

    regions = []
    # Standard bracket path: 1/16 meets 8/9, 5/12 meets 4/13, and so on.
    bracket_order = (1, 8, 5, 4, 6, 3, 7, 2)
    for region in REGIONS:
        games = [{"top": region_slots[region][seed], "bottom": region_slots[region][17 - seed]}
                 for seed in bracket_order]
        regions.append({"name": region, "games": games})

    selected = {team["team"] for team in field}
    next_out = [team for team in ranked if team["team"] not in selected][:4]
    return {
        "through_date": ranked[0]["through_date"],
        "field": field,
        "regions": regions,
        "first_four": first_four,
        "last_four_in": play_in_at_large,
        "first_four_out": next_out,
        "auto_count": len(automatic),
        "at_large_count": len(at_large),
        "proxy_count": len(proxy_conferences),
        "method": "Latest NET order; one automatic place per conference, using a recorded tournament winner when available or that league's NET leader otherwise. Remaining places go to the highest NET teams. Seeding and regions are an estimate.",
    }
