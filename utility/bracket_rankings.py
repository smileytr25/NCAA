"""Selection ranking for bracket projections.

The order is an editorial estimate, not an NCAA formula. KenPom (predictive
strength) and the AP poll (how the sport currently sees each team) drive it.
Record and schedule strength only break ties, because early in a season they
mostly measure who has played soft opponents. When the NET is published it
joins the blend, and Quadrant results adjust the order the way the committee's
team sheets do.
"""


def _rank_map(rows, key, reverse=False):
    values = [(row["team"], row.get(key)) for row in rows if row.get(key) is not None]
    values.sort(key=lambda item: item[1], reverse=reverse)
    return {team: rank for rank, (team, _) in enumerate(values, 1)}


# Rank-space weights. Each applies only to teams that have that signal, and the
# remaining weights are renormalized.
KENPOM_WEIGHT = 0.65
AP_WEIGHT = 0.35
NET_BLEND = (("kenpom", 0.45), ("ap", 0.30), ("net", 0.25))
UNRANKED_AP_FLOOR = 26


def _resume_adjustment(row):
    """Rank points the Quadrant résumé moves a team; positive is better."""
    if not any(key in row for key in ("quad1_wins", "quad2_wins", "quad3_losses", "quad4_losses")):
        return 0.0
    n = lambda key: row.get(key) or 0
    return (3 * n("quad1_wins") + n("quad2_wins") + 0.5 * n("road_wins")
            - 3 * n("quad3_losses") - 6 * n("quad4_losses"))


def build_composite_rankings(teams, kenpom=(), ap=(), standings=(), sos=(), through_date=None, net=()):
    """Return NET-shaped rows ordered by `selection_rank`, best first."""
    rows = {row["team"]: dict(row) for row in teams if row.get("team") and row.get("conference") != "Not D1"}
    for source, fields in ((kenpom, ("kenpom_rank", "net_rating")), (ap, ("ap_rank",))):
        for item in source:
            row = rows.get(item.get("team"))
            if row:
                for field in fields:
                    source_field = "rank" if field == "ap_rank" else field
                    if item.get(source_field) is not None:
                        row[field] = item[source_field]
                row.setdefault("logo_url", item.get("logo_url"))
    for item in net:
        row = rows.get(item.get("team"))
        if row and item.get("net_rank") is not None:
            for key, value in item.items():
                if key not in ("team", "conference", "net_rank", "through_date") and value is not None:
                    row[key] = value
            row["net"] = item["net_rank"]
    for source, field in ((standings, "record_pct"), (sos, "sos")):
        for item in source:
            row = rows.get(item.get("team"))
            if row:
                row.update({key: item[key] for key in ("wins", "losses") if key in item and row.get(key) is None})
                if item.get(field) is not None:
                    row[field] = item[field]

    for row in rows.values():
        wins, losses = row.get("wins", 0) or 0, row.get("losses", 0) or 0
        row["record_pct"] = row.get("record_pct", wins / max(1, wins + losses))

    values = list(rows.values())
    # Record and schedule strength: tie-breaks, and the stand-in for a team
    # that has no KenPom rating yet.
    form_ranks = {}
    for row in values:
        row["_form"] = (0.5 * (row.get("sos") if row.get("sos") is not None else 0.5)
                        + 0.5 * row["record_pct"])
    for rank, row in enumerate(sorted(values, key=lambda r: (-r["_form"], r["team"])), 1):
        form_ranks[row["team"]] = rank

    ap_poll_exists = any(row.get("ap_rank") is not None for row in values)
    for row in values:
        kenpom_rank = row.get("kenpom_rank")
        kp = kenpom_rank if kenpom_rank is not None else form_ranks[row["team"]]
        components = [("kenpom", kp)]
        if ap_poll_exists:
            ap_value = row["ap_rank"] if row.get("ap_rank") is not None else max(UNRANKED_AP_FLOOR, kp)
            components.append(("ap", ap_value))
        if row.get("net") is not None:
            components.append(("net", row["net"]))
        weights = dict(NET_BLEND) if row.get("net") is not None else {"kenpom": KENPOM_WEIGHT, "ap": AP_WEIGHT}
        total = sum(weights[name] for name, _ in components)
        blend = sum(weights[name] * value for name, value in components) / total
        row["selection_score"] = round(blend - _resume_adjustment(row), 3)
        row["ranking_source"] = "composite"
        row["through_date"] = through_date
        row["form_rank"] = form_ranks[row["team"]]
        row["kenpom_rank"] = kenpom_rank
        row["ap_rank"] = row.get("ap_rank")

    ordered = sorted(values, key=lambda row: (row["selection_score"], row["kenpom_rank"] or 999, row["form_rank"], row["team"]))
    basis = "KenPom and AP poll" if ap_poll_exists else "KenPom"
    if net:
        basis += " with the NET and Quadrant results"
    for rank, row in enumerate(ordered, 1):
        row.pop("_form", None)
        row["selection_rank"] = rank
        row["ranking_basis"] = basis
        # Only a published NET may be labeled as one.
        row["net_rank"] = row.pop("net", None)
    return ordered
