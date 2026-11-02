"""Compare raw averages with opponent adjustment on a later, held-out period."""

import argparse
from datetime import date, timedelta
import json

import numpy as np
import pandas as pd
from dotenv import load_dotenv

from utility.db import get_db_connection
from modeling.adjusted_efficiency import AdjustedEfficiencyModel
from modeling.data import load_history


def evaluate(history, start, end, ridge=8):
    before = history[pd.to_datetime(history.date) < pd.Timestamp(start)]
    tests = history[(pd.to_datetime(history.date) >= pd.Timestamp(start)) & (pd.to_datetime(history.date) <= pd.Timestamp(end))]
    tests = tests[tests.team_is_d1 & tests.opponent_is_d1].drop_duplicates("gameid")
    model = AdjustedEfficiencyModel(before, ridge=ridge)
    means = before.groupby("team")[["team_ortg", "team_drtg", "team_poss"]].mean()
    home = before[before.location == "home"]
    edge = min(4, max(0, float((home.team_pts - home.opponent_pts).mean()) / 2))
    samples = {name: {"score_errors": [], "margin_errors": [], "correct": []} for name in ("raw", "adjusted")}
    for game in tests.itertuples():
        if min(model.games.get(game.team, 0), model.games.get(game.opponent, 0)) < 3:
            continue
        predicted = model.estimate(game.team, game.opponent, game.location)
        first, second = means.loc[game.team], means.loc[game.opponent]
        pace = (first.team_poss + second.team_poss) / 2
        site = {"home": 1, "away": -1}.get(game.location, 0)
        raw = (pace * (first.team_ortg + second.team_drtg) / 200 + site * edge,
               pace * (second.team_ortg + first.team_drtg) / 200 - site * edge)
        adjusted = predicted[game.team]["median_pts"], predicted[game.opponent]["median_pts"]
        if not all(np.isfinite(value) for value in raw):
            continue
        for name, (a, b) in (("raw", raw), ("adjusted", adjusted)):
            samples[name]["score_errors"].extend([abs(a - game.team_pts), abs(b - game.opponent_pts)])
            samples[name]["margin_errors"].append(abs((a - b) - (game.team_pts - game.opponent_pts)))
            samples[name]["correct"].append((a > b) == (game.team_pts > game.opponent_pts))
    return {name: {"games": len(values["correct"]), "score_mae": round(float(np.mean(values["score_errors"])), 3),
                   "margin_mae": round(float(np.mean(values["margin_errors"])), 3),
                   "winner_accuracy": round(float(np.mean(values["correct"])), 4)} for name, values in samples.items()}


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", default="2025-26")
    parser.add_argument("--start", default="2026-02-01")
    parser.add_argument("--end", default="2026-03-15")
    args = parser.parse_args()
    with get_db_connection() as connection:
        history = load_history(connection, date.fromisoformat(args.end) + timedelta(days=1), args.season)
    print(json.dumps({"start": args.start, "end": args.end, "results": evaluate(history, args.start, args.end)}, indent=2))


if __name__ == "__main__":
    main()
