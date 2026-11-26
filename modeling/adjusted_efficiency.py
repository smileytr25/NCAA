"""Regularized offense, opposing defense, and venue effects per 100 possessions."""

import math
import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix, diags, vstack
from scipy.sparse.linalg import lsqr

MODEL_VERSION = "opponent-adjusted-v3-venues"

# Settings for bracket projections, chosen by a walk-forward test on every 2025-26 D-I game (weekly refits,
# Dec-Apr, 4,507 games): less shrinkage plus a partial 3-point luck correction cut log loss from 0.572 to 0.560
# and raised winner accuracy from 69.3% to 70.0%, better in every month. The defaults stay as they are because
# the trained point model was fit on features built with them.
TOURNAMENT_SETTINGS = {"ridge": 3.0, "three_point_luck": 0.5}

class AdjustedEfficiencyModel:
    def __init__(self, history, season=None, ridge=8.0, three_point_luck=0.0):
        """`three_point_luck` (0-1) is the share of each game's 3-point make rate above or below the
        national rate that is treated as noise: points are moved toward what the same attempts would
        have scored at the national rate. Opponent 3-point percentage is mostly luck; volume is not."""
        # If history passed is empty, raise 
        if history.empty:
            raise ValueError("No completed games are available before this date")

        self.season = season or history["season"].max() # Assign season as passed season or max season in history

        frame = history[history["season"] == self.season].copy() # Ensure history only contains the requested season

        # If team and opponent d1 membership indicators are present, filter on them
        if {"team_is_d1", "opponent_is_d1"}.issubset(frame.columns):
            frame = frame[frame.team_is_d1 & frame.opponent_is_d1].copy()

        # If gameid is present, deduplicate on gameid, team 
        if "gameid" in frame:
            frame = frame.drop_duplicates(["gameid", "team"])

        # Ensure proper data types for team points and team and opponent possessions
        for key in ("team_poss", "opponent_poss", "team_pts"):
            frame[key] = pd.to_numeric(frame.get(key, pd.Series(index=frame.index, dtype=float)), errors="coerce")
        
        observed_pace = frame.loc[frame.team_poss.between(45, 130), "team_poss"].median() # Get the median national pace amongst nonextreme possession values 
        self.national_pace = float(observed_pace) if pd.notna(observed_pace) else 70.0 # Set the national pace to that median, fallsback to default of 70

        # Create a n x 2 frame of each game's team and opponent possession values replacing inplausible values with NaN
        sides = (
            frame[["team_poss", "opponent_poss"]]
            .where(
                frame[["team_poss", "opponent_poss"]]
                .apply(lambda col: col.between(45, 130))
            )
        )

        # Estimate one game pace:
        # - Average both possession values when they are valid and within 20%.
        # - If they differ by more than 20%, use the larger value because one side
        #   may be incomplete or undercounted.
        # - If only one value is valid, use that value.
        # - If neither is valid, use the national median pace.
        frame["pace"] = (
            sides
            .mean(axis=1)
            .where(
                sides.min(axis=1) >= .8 * sides.max(axis=1), 
                sides.max(axis=1)
            )
            .fillna(self.national_pace)
        )
        
        points = frame.team_pts.astype(float)
        if three_point_luck and {"team_fg3m", "team_fg3a"}.issubset(frame.columns):
            made = pd.to_numeric(frame.team_fg3m, errors="coerce")
            attempts = pd.to_numeric(frame.team_fg3a, errors="coerce")
            known = made.notna() & attempts.notna()
            if attempts[known].sum() > 0:
                rate = made[known].sum() / attempts[known].sum()
                points = points - (three_point_luck * 3 * (made - attempts * rate)).where(known, 0.0)
        frame["efficiency"] = points * 100 / frame.pace # Calculate efficiency (or ORTG) from the derived pace and (luck-adjusted) points

        # Count the number of possession values that were repaired 
        self.repaired_possessions = int(
            (
                ~frame.team_poss.between(45, 130) | 
                (sides.max(axis=1) - sides.min(axis=1) > .2 * sides.max(axis=1))
            ).sum()
        )

        frame = frame[np.isfinite(frame.efficiency) & frame.team.notna() & frame.opponent.notna()].copy() # Filter frame to valid values 
        
        # Using 6 as a practical choice for minimum number of rows needed, otherwise raise
        if len(frame) < 6:
            raise ValueError("Not enough scoring data for opponent-adjusted ratings")

        self.history = frame # Store the cleaned frame in the model's history attribute 
        self.teams = sorted(set(frame.team) | set(frame.opponent)) # Store the union of team and opponent values in the model's teams attribute
        self.index = {team: index for index, team in enumerate(self.teams)} # Store a team-index lookup 

        n, count = len(self.teams), len(frame) # Get number of unique teams and number of rows in frame

        # Create two arrays of indices to identify teams using the lookup
        own = frame.team.map(self.index).to_numpy()
        other = frame.opponent.map(self.index).to_numpy()

        site = frame.location.map({"home": 1.0, "away": -1.0, "neutral": 0.0}).fillna(0).to_numpy() # Get an array of the site mapping home, away, and neutral

        self.national_efficiency = float(np.average(frame.efficiency, weights=frame.pace)) # Sets a national average efficiency weighted by possessions 

        rows = np.repeat(np.arange(count), 3) # Creates an array with 3 rows per game in the history
        columns = np.column_stack([own, n + other, np.full(count, 2 * n)]).ravel()
        values = np.column_stack([np.ones(count), np.ones(count), site]).ravel()
        design = coo_matrix((values, (rows, columns)), shape=(count, 2 * n + 1)).tocsr()

        penalties = np.r_[np.full(2 * n, math.sqrt(ridge)), math.sqrt(200.0)] # Create an array of penalties: sqrt(ridge) for offense and defense of each team and sqrt(200) for venue

        # Start with the assumption that every team's rating adjustment is 0 and the venue effect is 1.5 points per 100 possessions
        prior = np.zeros(2 * n + 1)
        prior[-1] = 1.5 * 100 / self.national_pace

        target = frame.efficiency.to_numpy() - self.national_efficiency
        solution = lsqr(vstack([design, diags(penalties)]).tocsr(),
                        np.r_[target, penalties * prior], atol=1e-9, btol=1e-9)[0]
                        
        self.offense = solution[:n]
        self.defense = solution[n:2 * n]
        self.home_effect = float(np.clip(solution[-1], 0, 4 * 100 / (2 * self.national_pace)))
        fitted = self.national_efficiency + self.offense[own] + self.defense[other] + site * self.home_effect
        self.residuals = (frame.efficiency.to_numpy() - fitted) * frame.pace.to_numpy() / 100
        self.games = frame.groupby("team").size().to_dict()
        pace = frame.groupby("team").pace.agg(["sum", "count"])
        self.pace = ((pace["sum"] + ridge * self.national_pace) / (pace["count"] + ridge)).to_dict()
        self.sos = {}
        for name, group in frame.groupby("team"):
            ids = group.opponent.map(self.index).to_numpy()
            self.sos[name] = float(np.mean(self.offense[ids] - self.defense[ids]))

    def ratings(self, team):
        if team not in self.index or self.games.get(team, 0) < 3:
            raise ValueError(f"{team} needs at least three stored games for an adjusted estimate")
        index = self.index[team]
        return {"adjusted_offense": round(float(self.national_efficiency + self.offense[index]), 2),
                "adjusted_defense": round(float(self.national_efficiency + self.defense[index]), 2),
                "adjusted_margin": round(float(self.offense[index] - self.defense[index]), 2),
                "schedule_strength": round(self.sos.get(team, 0), 2), "games": self.games[team]}

    def _deviation(self, team):
        """Single-game scoring spread for a team, shrunk toward the national spread. Cached."""
        cache = self.__dict__.setdefault("_deviations", {})
        if team not in cache:
            if "_national_variance" not in self.__dict__:
                self._national_variance = float(np.var(self.residuals))
                self._team_column = self.history.team.to_numpy()
            residuals = self.residuals[self._team_column == team]
            variance = (len(residuals) * float(np.var(residuals)) + 8 * self._national_variance) / (len(residuals) + 8)
            cache[team] = max(8.0, math.sqrt(variance))
        return cache[team]

    def estimate(self, team, opponent, location="neutral"):
        if location not in {"home", "away", "neutral"}:
            raise ValueError("Location must be home, away, or neutral")
        first, second = self.ratings(team), self.ratings(opponent)
        pace = (self.pace[team] + self.pace[opponent]) / 2
        site = {"home": 1, "away": -1, "neutral": 0}[location]
        i, j = self.index[team], self.index[opponent]
        expected = [pace * (self.national_efficiency + self.offense[i] + self.defense[j] + site * self.home_effect) / 100,
                    pace * (self.national_efficiency + self.offense[j] + self.defense[i] - site * self.home_effect) / 100]
        result = {}
        quantiles = {5: -1.644854, 10: -1.281552, 25: -.67449, 75: .67449, 90: 1.281552, 95: 1.644854}
        for name, other, expected_score, rating in zip((team, opponent), (opponent, team), expected, (first, second)):
            deviation = self._deviation(name)
            median = round(max(0.0, float(expected_score)), 1)
            prediction = {"team": name, "opponent": other, "median_pts": median,
                          "games_used": rating["games"], **rating}
            prediction.update({f"q{p}": round(max(0, median + z * deviation), 1) for p, z in quantiles.items()})
            for coverage, low, high in ((50, 25, 75), (80, 10, 90), (90, 5, 95)):
                prediction[f"range_{coverage}"] = [prediction[f"q{low}"], prediction[f"q{high}"]]
            result[name] = prediction
        result.update(method="opponent_adjusted", model_version=MODEL_VERSION, season=self.season,
                      data_through=pd.to_datetime(self.history["date"]).max().date().isoformat(),
                      location=location, home_court_margin=round(2 * self.home_effect * pace / 100, 2))
        return result
