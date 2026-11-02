"""Opponent-adjusted fallback for unavailable trained model artifacts."""

from modeling.adjusted_efficiency import AdjustedEfficiencyModel


def estimate_matchup(team, opponent, location, history, model=None):
    model = model or AdjustedEfficiencyModel(history)
    return model.estimate(team, opponent, location)
