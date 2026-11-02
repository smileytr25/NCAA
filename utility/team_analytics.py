"""Box-score analytics with explicit denominators and point-in-time samples."""

from statistics import pstdev

CONCENTRATION_STATS = {"pts": "Points", "ast": "Assists", "trb": "Rebounds",
                       "mp": "Minutes", "fg3m": "Made threes"}
FACTOR_STATS = ("fgm", "fg3m", "fga", "fta", "ftm", "tov", "orb", "drb")


def ratio(numerator, denominator):
    return round(100 * numerator / denominator, 2) if numerator is not None and denominator else None


def four_factors(row, prefix="team", opposite="opponent"):
    def value(stat, side=prefix):
        raw = row.get(f"{side}_{stat}")
        return float(raw) if raw is not None else None
    fg, three, fga, fta, ft, tov, orb = [value(s) for s in ("fgm", "fg3m", "fga", "fta", "ftm", "tov", "orb")]
    drb = value("drb", opposite)
    return {
        "efg": ratio(fg + .5 * three, fga) if fg is not None and three is not None else None,
        "tov": ratio(tov, fga + .475 * fta + tov) if all(v is not None for v in (fga, fta, tov)) else None,
        "orb": ratio(orb, orb + drb) if orb is not None and drb is not None else None,
        "ftr": ratio(ft, fga),
    }


def concentration(players):
    """Shares use season totals, not a sum of per-game averages."""
    result = []
    for stat, label in CONCENTRATION_STATS.items():
        known = [row for row in players if row.get(stat) is not None]
        total = sum(float(row[stat]) for row in known)
        ranked = sorted(known, key=lambda row: (-float(row[stat]), row["player"]))
        shares = [{"player": row["player"], "total": float(row[stat]),
                   "share": ratio(float(row[stat]), total), "photo_url": row.get("photo_url")}
                  for row in ranked if float(row[stat]) > 0]
        hhi = sum((float(row[stat]) / total) ** 2 for row in known) if total else None
        result.append({"stat": stat, "label": label, "total": total if known else None,
                       "top_one": ratio(sum(row["total"] for row in shares[:1]), total),
                       "top_three": ratio(sum(row["total"] for row in shares[:3]), total),
                       "top_five": ratio(sum(row["total"] for row in shares[:5]), total),
                       "effective_contributors": round(1 / hhi, 2) if hhi else None,
                       "hhi": round(hhi, 4) if hhi else None, "players": shares})
    return result


def resilience(games):
    ordered = sorted(games, key=lambda g: (str(g["date"]), g["gameid"]))
    ordered = [g for g in ordered if g.get("team_pts") is not None and g.get("opponent_pts") is not None]
    def margin(g):
        return g["team_pts"] - g["opponent_pts"]
    def record(rows):
        return {"wins": sum(margin(g) > 0 for g in rows), "games": len(rows),
                "win_pct": ratio(sum(margin(g) > 0 for g in rows), len(rows))}
    close = [g for g in ordered if abs(margin(g)) <= 5]
    bounce = [g for i, g in enumerate(ordered) if i and margin(ordered[i - 1]) < 0]
    road = [g for g in ordered if g.get("location") == "away"]
    neutral = [g for g in ordered if g.get("location") == "neutral"]
    underdog = [g for g in ordered if g.get("historical_opponent_rank") is not None and
                (g.get("historical_team_rank") is None or g["historical_team_rank"] > g["historical_opponent_rank"])]
    margins = [margin(g) for g in ordered]
    return {"close": record(close), "bounce_back": record(bounce), "away": record(road),
            "neutral": record(neutral), "ranked_underdog": record(underdog),
            "margin_sd": round(pstdev(margins), 2) if len(margins) > 1 else None,
            "average_margin": round(sum(margins) / len(margins), 2) if margins else None,
            "blowout_wins": sum(m >= 20 for m in margins), "blowout_losses": sum(m <= -20 for m in margins),
            "games": len(ordered),
            "game_log": [{"gameid": g["gameid"], "date": str(g["date"])[:10], "opponent": g["opponent"],
                          "margin": margin(g), "location": g.get("location")} for g in ordered]}


def factor_profile(team_totals, cohort):
    offense, defense = four_factors(team_totals), four_factors(team_totals, "opponent", "team")
    peers = [(four_factors(row), four_factors(row, "opponent", "team"))
             for row in cohort if row["games"] >= 3]
    factors = []
    for key, label in (("efg", "Shooting"), ("tov", "Ball security"), ("orb", "Rebounding"), ("ftr", "Free throws")):
        percentiles = []
        for side, values in enumerate((offense, defense)):
            value = values[key]
            pool = [peer[side][key] for peer in peers if peer[side][key] is not None]
            high_is_good = (key != "tov") if side == 0 else (key == "tov")
            worse = sum((v < value if high_is_good else v > value) for v in pool) if value is not None else 0
            ties = sum(v == value for v in pool)
            percentiles.append(round(100 * (worse + .5 * ties) / len(pool), 1)
                               if pool and value is not None and team_totals.get("games", 0) >= 3 else None)
        factors.append({"key": key, "label": label, "offense": offense[key], "defense": defense[key],
                        "offense_percentile": percentiles[0], "defense_percentile": percentiles[1]})
    return {"factors": factors, "cohort_size": len(peers), "minimum_games": 3}
