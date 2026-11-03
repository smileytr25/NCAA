"""Team-specific early-season priors from cutoff-safe adjusted efficiencies.

This is our approximation using stored KenPom ratings, not KenPom FanMatch.
Opponent effects are additive around the snapshot's national mean. Tempo is
combined similarly. Intervals use historical scoring variation as a broad prior;
they are not claimed to be calibrated KenPom prediction intervals.
"""
import math

import numpy as np
import pandas as pd

from utility.util import get_season


def eligible_snapshot(rankings, gamedate):
    if rankings is None or rankings.empty:
        return pd.DataFrame()
    day = pd.Timestamp(gamedate)
    rows = rankings[(rankings.season == get_season(gamedate)) &
                    (pd.to_datetime(rankings.ranking_date) < day)].copy()
    if rows.empty:
        return rows
    rows = rows[pd.to_datetime(rows.ranking_date) == pd.to_datetime(rows.ranking_date).max()]
    for col, low, high in [('off_rating', 50, 180), ('def_rating', 50, 180), ('tempo', 40, 110)]:
        rows[col] = pd.to_numeric(rows[col], errors='coerce')
        rows = rows[rows[col].between(low, high)]
    return rows.drop_duplicates('team')


def estimate_kenpom(team, opponent, gamedate, location, rankings, history):
    rows = eligible_snapshot(rankings, gamedate)
    by_team = rows.set_index('team') if not rows.empty else pd.DataFrame()
    if team not in by_team.index or opponent not in by_team.index:
        raise ValueError('Both teams need cutoff-safe KenPom efficiencies and tempo')
    if location not in {'home', 'away', 'neutral'}:
        raise ValueError('Invalid venue')
    a, b = by_team.loc[team], by_team.loc[opponent]
    national_efficiency = float((rows.off_rating.mean() + rows.def_rating.mean()) / 2)
    pace = float(np.clip(a.tempo + b.tempo - rows.tempo.mean(), 45, 95))
    site = {'home': 1.5, 'away': -1.5, 'neutral': 0}[location]
    scores = [pace * (a.off_rating + b.def_rating - national_efficiency) / 100 + site,
              pace * (b.off_rating + a.def_rating - national_efficiency) / 100 - site]
    valid_history = history[pd.to_datetime(history.date) < pd.Timestamp(gamedate)].copy() if not history.empty else history
    if not valid_history.empty:
        valid_history = valid_history[valid_history.season == valid_history.season.max()]
        if 'gameid' in valid_history:
            valid_history = valid_history.drop_duplicates(['gameid', 'team'])
    all_points = pd.to_numeric(valid_history.get('team_pts', pd.Series(dtype=float)), errors='coerce').dropna()
    national_variance = float(all_points.var()) if len(all_points) >= 10 else 144.0
    result = {}
    for name, other, expected in zip((team, opponent), (opponent, team), scores):
        points = pd.to_numeric(valid_history.loc[valid_history.team == name, 'team_pts'], errors='coerce').dropna() if not valid_history.empty else pd.Series(dtype=float)
        variance = ((len(points) - 1) * float(points.var()) + 8 * national_variance) / (len(points) - 1 + 8) if len(points) >= 2 else national_variance
        deviation = max(12.0, math.sqrt(max(0, variance)))
        median = round(max(0, float(expected)), 1)
        prediction = dict(team=name, opponent=other, median_pts=median, games_used=0,
                          method='kenpom_prior', historical_scores_used=len(points))
        for p, z in [(5, -1.644854), (10, -1.281552), (25, -.67449), (75, .67449), (90, 1.281552), (95, 1.644854)]:
            prediction[f'q{p}'] = round(max(0, median + z * deviation), 1)
        result[name] = prediction
    snapshot = pd.to_datetime(rows.ranking_date).max().date().isoformat()
    result.update(method='kenpom_prior', season=get_season(gamedate), location=location,
                  kenpom_date=snapshot, data_through=snapshot, expected_possessions=round(pace, 1),
                  home_court_margin=0.0 if location == 'neutral' else 3.0)
    return result
