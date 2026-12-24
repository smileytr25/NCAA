"""Compare season rosters using source IDs, with cautious box-score fallbacks."""

from collections import Counter, defaultdict
import re
import unicodedata

from utility.rosters import photo_url
from utility.team_analytics import CONCENTRATION_STATS, concentration, ratio


STAT_LABELS = {
    "mp": "Minutes", "pts": "Points", "trb": "Rebounds", "ast": "Assists",
    "stl": "Steals", "blk": "Blocks", "fg3m": "Three-pointers",
    "orb": "Offensive rebounds", "drb": "Defensive rebounds", "fgm": "Field goals",
    "fga": "Field goal attempts", "fg3a": "Three-point attempts",
    "ftm": "Free throws", "fta": "Free throw attempts", "tov": "Turnovers", "pf": "Fouls",
}


def name_key(value):
    return " ".join(unicodedata.normalize("NFKC", value or "").replace("–", "-").replace("’", "'").casefold().split())


_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}


def player_key(value):
    """A player's name for matching across sources: box scores and rosters disagree on periods and on generational
    suffixes ("Mikel Brown Jr." against "Mikel Brown")."""
    parts = name_key(value).replace(".", "").replace(",", " ").split()
    while len(parts) > 1 and parts[-1] in _SUFFIXES:
        parts.pop()
    return " ".join(parts)


def previous_season(season):
    year = int(season[:4]) - 1
    return f"{year}-{str(year + 1)[-2:]}"


def class_experience(value):
    """Class standing above freshman; this is not actual eligibility or age."""
    value = re.sub(r"^(RS|R)[- .]*", "", (value or "").upper())
    return {"FR": 0, "SO": 1, "JR": 2, "SR": 3, "GR": 4, "GS": 4,
            "FRESHMAN": 0, "SOPHOMORE": 1, "JUNIOR": 2, "SENIOR": 3,
            "GRADUATE": 4}.get(value)


def experience(roster):
    values = [class_experience(row.get("class_year")) for row in roster]
    known = [value for value in values if value is not None]
    counts = Counter(values)
    return {"average": round(sum(known) / len(known), 2) if known else None,
            "known": len(known), "total": len(roster),
            "distribution": [{"class_year": label, "count": counts[index]}
                             for index, label in enumerate(("FR", "SO", "JR", "SR", "GR"))]
                            + [{"class_year": "Unknown", "count": counts[None]}]}


def production(rows):
    if not rows:
        return None
    gp = sum(row.get("gp") or 0 for row in rows)
    totals = {}
    for stat in STAT_LABELS:
        values = [float(row[stat]) for row in rows if row.get(stat) is not None]
        totals[stat] = sum(values) if values else None
    pg = {key: round(value / gp, 2) if value is not None and gp else None for key, value in totals.items()}
    def ratio(numerator, denominator):
        return round(numerator / denominator, 4) if numerator is not None and denominator else None
    fg, fg3, fga, fta, pts, ast, tov = [totals[key] for key in ("fgm", "fg3m", "fga", "fta", "pts", "ast", "tov")]
    return {"gp": gp, "totals": totals, "per_game": pg,
            "fg_pct": ratio(fg, fga), "fg3_pct": ratio(fg3, totals["fg3a"]),
            "ft_pct": ratio(totals["ftm"], fta),
            "efg_pct": ratio(fg + 0.5 * fg3, fga) if fg is not None and fg3 is not None else None,
            "ts_pct": ratio(pts, 2 * (fga + 0.475 * fta)) if fga is not None and fta is not None else None,
            "assist_turnover_ratio": ratio(ast, tov)}


def build_transition(team, season, current, prior_rosters, prior_stats, aliases=()):
    target = name_key(team)
    known_teams = {name_key(row["team"]): row["team"] for row in current + prior_rosters}
    team_aliases = {}
    for source, canonical in aliases:
        source_key, canonical_key = name_key(source), name_key(canonical)
        if canonical_key == target or canonical_key in known_teams:
            team_aliases[source_key] = canonical_key
        elif source_key == target or source_key in known_teams:
            team_aliases[canonical_key] = source_key
    team_aliases[target] = target
    def team_key(value):
        key = name_key(value)
        return team_aliases.get(key, key)

    by_id, by_name = defaultdict(list), defaultdict(list)
    for row in prior_rosters:
        by_id[row["player_id"]].append(row)
        by_name[(team_key(row["team"]), player_key(row["player"]))].append(row)
    names_across_seasons = defaultdict(set)
    for row in prior_rosters + current:
        names_across_seasons[player_key(row["player"])].add(row["player_id"])
    stats = []
    for raw in prior_stats:
        row = dict(raw)
        row["team_key"] = team_key(row["team"])
        matches = by_name.get((row["team_key"], player_key(row["player"])), [])
        ids = {match["player_id"] for match in matches}
        if not ids:
            # A suffix or display name can change between a box score and roster.
            # The current roster's name can still identify the same stable ID.
            ids = {player_id for player_id in names_across_seasons[player_key(row["player"])]
                   if not by_id.get(player_id) or any(team_key(origin["team"]) == row["team_key"] for origin in by_id[player_id])}
        row["player_id"] = next(iter(ids)) if len(ids) == 1 else None
        stats.append(row)

    previous = [dict(row) for row in prior_rosters if team_key(row["team"]) == target]
    previous_roster_available = bool(previous)
    # Box scores fill gaps when the prior roster has not been imported.
    for row in stats:
        if row["team_key"] == target and not any(
                (row.get("player_id") and p.get("player_id") == row["player_id"])
                or player_key(p["player"]) == player_key(row["player"]) for p in previous):
            previous.append({"player": row["player"], "team": team,
                             "player_id": row.get("player_id"), "class_year": None})

    def compatible_stats(player):
        known_origins = {team_key(row["team"]) for row in by_id.get(player.get("player_id"), [])}
        return [row for row in stats if
                (player.get("player_id") and row.get("player_id") == player["player_id"])
                or (not row.get("player_id") and player_key(row["player"]) == player_key(player["player"])
                    and (not known_origins or row["team_key"] in known_origins))]

    returning, transfers, freshmen, unknown = [], [], [], []
    for raw in current:
        player = dict(raw)
        evidence = by_id.get(player["player_id"], [])
        matching_stats = compatible_stats(player)
        own_stats = [row for row in matching_stats if row["team_key"] == target]
        if any(team_key(row["team"]) == target for row in evidence) or (own_stats and len({row["team_key"] for row in matching_stats}) == 1):
            status = "returning"
            origins = [team]
            player_stats = own_stats
        elif evidence:
            status = "transfer"
            origins = sorted({row["team"] for row in evidence})
            origin_keys = {team_key(origin) for origin in origins}
            player_stats = [row for row in matching_stats if row["team_key"] in origin_keys]
        elif len({row["team_key"] for row in matching_stats}) == 1:
            status = "transfer"
            origins = sorted({row["team"] for row in matching_stats})
            player_stats = matching_stats
        else:
            status = "freshman" if class_experience(player.get("class_year")) == 0 and not matching_stats else "unknown"
            origins, player_stats = [], []
        player.update(status=status, previous_teams=origins, previous_stats=production(player_stats),
                      photo_url=photo_url(player["player_id"]))
        {"returning": returning, "transfer": transfers, "freshman": freshmen, "unknown": unknown}[status].append(player)

    returning_ids = {row["player_id"] for row in returning}
    returning_names = {player_key(row["player"]) for row in returning}
    departed = []
    for row in previous:
        retained = row.get("player_id") in returning_ids if row.get("player_id") else player_key(row["player"]) in returning_names
        if retained or not current:
            continue
        departed.append({**row, "status": "departed", "previous_stats": production([
            stat for stat in compatible_stats(row) if stat["team_key"] == target]),
            "photo_url": photo_url(row["player_id"]) if row.get("player_id") else None})

    own_stats = [row for row in stats if row["team_key"] == target]
    team_production = production(own_stats)
    retained_production = production([row for row in own_stats if
        row.get("player_id") in returning_ids or (not row.get("player_id") and player_key(row["player"]) in returning_names)])
    retention = []
    for stat, label in STAT_LABELS.items():
        total = team_production["totals"][stat] if team_production else None
        retained = (retained_production["totals"][stat] if retained_production else 0) if current else None
        retention.append({"stat": stat, "label": label, "previous_total": total,
                          "returning_total": retained,
                          "percent": round(100 * retained / total, 1) if total and retained is not None else None})

    before, after = experience(previous), experience(current)
    delta = round(after["average"] - before["average"], 2) if after["average"] is not None and before["average"] is not None else None
    notes = []
    previous_display = [{**row,
        "status": ("returning" if (row.get("player_id") in returning_ids if row.get("player_id") else player_key(row["player"]) in returning_names)
                   else "departed") if current else "unknown",
        "previous_stats": production([stat for stat in compatible_stats(row) if stat["team_key"] == target]),
        "photo_url": photo_url(row["player_id"]) if row.get("player_id") else None,
    } for row in previous]
    # Compare roles within their original teams. Incoming percentages from
    # different teams are deliberately never added or projected forward.
    origin_stats = defaultdict(list)
    for row in stats:
        origin_stats[row["team_key"]].append(row)
    for player in previous_display + departed + transfers:
        matching = compatible_stats(player)
        origins = {team_key(origin) for origin in player.get("previous_teams", [team])}
        player["production_roles"] = []
        for origin in sorted(origins):
            source = origin_stats.get(origin, [])
            own = [row for row in matching if row["team_key"] == origin]
            if not own or not source:
                continue
            shares = []
            for stat, label in CONCENTRATION_STATS.items():
                total = sum(float(row.get(stat) or 0) for row in source)
                contributed = sum(float(row.get(stat) or 0) for row in own)
                rank = 1 + sum(float(row.get(stat) or 0) > contributed for row in source) if contributed > 0 else None
                shares.append({"stat": stat, "label": label, "share": ratio(contributed, total), "rank": rank})
            player["production_roles"].append({"team": source[0]["team"], "shares": shares})
    prior_concentration = concentration(own_stats)
    departing_names = {player_key(row["player"]) for row in departed}
    departing_ids = {row["player_id"] for row in departed if row.get("player_id")}
    for metric in prior_concentration:
        leaders = metric["players"][:3]
        for leader in leaders:
            row = next((s for s in own_stats if s["player"] == leader["player"]), {})
            leader["departed"] = ((row.get("player_id") in departing_ids if row.get("player_id")
                                   else player_key(leader["player"]) in departing_names) if current else None)
        metric["departed_top_three"] = sum(leader["departed"] is True for leader in leaders) if current else None
        metric["departed_top_three_share"] = round(sum(leader["share"] for leader in leaders if leader["departed"]), 2) if current and metric["total"] else None
    return {"team": team, "season": season, "previous_season": previous_season(season),
            "current_roster": returning + transfers + freshmen + unknown,
            "previous_roster": previous_display, "returning": returning, "departures": departed,
            "transfers": transfers, "freshmen": freshmen, "unclassified": unknown,
            "counts": {"previous": len(previous), "current": len(current), "returning": len(returning),
                       "departed": len(departed) if current and previous else None, "transfers": len(transfers),
                       "freshmen": len(freshmen), "unclassified": len(unknown)},
            "retention": retention, "experience": {"previous": before, "current": after, "change": delta},
            "concentration": prior_concentration,
            "roster_retention_percent": round(100 * len(returning) / len(previous), 1) if previous and current else None,
            "previous_stats_through": max((str(row["last_game_date"])[:10] for row in own_stats if row.get("last_game_date")), default=None),
            "coverage": {"current_roster": bool(current), "previous_roster": previous_roster_available,
                         "previous_stats": bool(own_stats)}, "notes": notes}
