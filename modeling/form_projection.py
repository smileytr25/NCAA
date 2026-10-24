"""Transparent matchup estimate when trained model artifacts are unavailable."""

import math

import pandas as pd


def estimate_matchup(team, opponent, location, history):
    if history.empty:
        raise ValueError("No completed games are available before this date")
    season = history["season"].max()
    season_games = history[history["season"] == season]
    first = season_games[season_games["team"] == team]
    second = season_games[season_games["team"] == opponent]
    if len(first) < 3 or len(second) < 3:
        raise ValueError("Both teams need at least three stored games for a form estimate")

    # Each side contributes half of the expected pace and efficiency. A modest
    # home adjustment is derived from the season's observed home scoring edge.
    home = season_games[season_games["location"] == "home"]
    home_edge = float((home["team_pts"] - home["opponent_pts"]).mean())
    home_edge = max(0.0, min(4.0, home_edge / 2)) if math.isfinite(home_edge) else 0.0

    def project(current, opposing, current_team, other_team, side):
        pace = (current["team_poss"].mean() + opposing["team_poss"].mean()) / 2
        offense = current["team_ortg"].mean()
        defense_allowed = opposing["team_drtg"].mean()
        if all(pd.notna(value) for value in (pace, offense, defense_allowed)):
            estimate = float(pace * (offense + defense_allowed) / 200)
        else:
            # Older or partially refreshed rows can lack possession and
            # efficiency fields. Preserve a useful estimate from scoring form.
            scoring = pd.concat([current["team_pts"], opposing["opponent_pts"]]).dropna()
            if scoring.empty:
                raise ValueError("The stored games do not contain enough scoring data")
            estimate = float(scoring.mean())
        if side == "home":
            estimate += home_edge
        elif side == "away":
            estimate -= home_edge
        if not math.isfinite(estimate):
            raise ValueError("The stored games do not contain enough efficiency data")

        variation = pd.concat([current["team_pts"], opposing["opponent_pts"]]).std()
        spread = 1.282 * max(9.0, float(variation) if pd.notna(variation) else 9.0)
        median = round(max(0.0, estimate), 1)
        # Match the trained model's percentile shape so both prediction
        # sources can drive the same distribution visualisation.
        q10 = max(0.0, median - spread)
        q90 = median + spread
        q25 = max(0.0, median - spread * 0.526)
        q75 = median + spread * 0.526
        q5 = max(0.0, median - spread * 1.283)
        q95 = median + spread * 1.283
        return {
            "team": current_team,
            "opponent": other_team,
            "median_pts": median,
            "q5": round(q5, 1), "q10": round(q10, 1),
            "q25": round(q25, 1), "q75": round(q75, 1),
            "q90": round(q90, 1), "q95": round(q95, 1),
            "range_50": [round(q25, 1), round(q75, 1)],
            "range_80": [round(q10, 1), round(q90, 1)],
            "range_90": [round(q5, 1), round(q95, 1)],
            "games_used": len(current),
        }

    opposite_location = {"home": "away", "away": "home"}.get(location, "neutral")
    return {
        team: project(first, second, team, opponent, location),
        opponent: project(second, first, opponent, team, opposite_location),
        "method": "form_estimate",
        "season": season,
        "data_through": pd.to_datetime(season_games["date"]).max().date().isoformat(),
    }
