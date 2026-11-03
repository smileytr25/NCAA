"""Gamma–Poisson remaining-score forecasts, anchored to pregame uncertainty.

Time is measured in regulation-game units. The latent scoring rate's Gamma prior
is moment-matched to the pregame median and 10–90% interval. Observed points and
elapsed time update that prior; unplayed points follow a negative binomial.
This is a count approximation, not a possession/play-by-play model. It does not
model late fouling, shared pace, or overtime that has not started.
"""
import math

import numpy as np
from scipy.stats import nbinom


def game_exposure(period, clock):
    """Return elapsed/remaining regulation-game units, including active OT."""
    try:
        period = int(period)
        minutes, seconds = map(int, str(clock).split(':'))
    except (ValueError, TypeError):
        return None
    length = 20 if period in (1, 2) else 5
    remaining = minutes + seconds / 60
    if period < 1 or not 0 <= seconds < 60 or minutes < 0 or remaining > length:
        return None
    if period <= 2:
        elapsed = period * 20 - remaining
        to_play = 40 - elapsed
    else:
        elapsed = 40 + (period - 2) * 5 - remaining
        to_play = remaining
    return elapsed / 40, to_play / 40


def _forecast(prior, score, elapsed, remaining):
    score = int(score)
    mu = float(prior['median_pts'])
    sigma = (float(prior['q90']) - float(prior['q10'])) / 2.5631031311
    if not math.isfinite(mu) or mu <= 0 or not math.isfinite(sigma):
        raise ValueError('Invalid pregame distribution')
    # A Poisson count has variance >= its mean. Preserve overdispersion where
    # the pregame model supports it; a near-Poisson prior handles narrower fits.
    rate_variance = max(sigma ** 2 - mu, mu * 0.01)
    alpha, beta = mu ** 2 / rate_variance + score, mu / rate_variance + elapsed
    mean = score + remaining * alpha / beta
    if remaining == 0:
        quantiles = [score] * 7
        points, probabilities = np.array([score]), np.array([1.0])
    else:
        distribution = nbinom(alpha, beta / (beta + remaining))
        quantiles = score + distribution.ppf([.05, .10, .25, .5, .75, .90, .95])
        # Deterministic summation avoids Monte Carlo jitter on each UI refresh.
        tail = int(distribution.ppf(1 - 1e-9))
        points = score + np.arange(tail + 1)
        probabilities = distribution.pmf(points - score)
        probabilities /= probabilities.sum()
    result = dict(prior, mean_pts=round(mean, 1), median_pts=float(quantiles[3]),
                  method='gamma_poisson_live')
    for key, value in zip(('q5', 'q10', 'q25', 'q75', 'q90', 'q95'),
                          [*quantiles[:3], *quantiles[4:]]):
        result[key] = float(value)
    return result, points, probabilities


def live_projection(prediction, game, pregame_metrics):
    """Return fresh forecasts/odds; never cache live results as pregame data."""
    exposure = game_exposure(game.get('espn_status_period'), game.get('espn_status_display_clock'))
    if not exposure or game.get('score_status') != 'in_progress':
        return None
    elapsed, remaining = exposure
    away, home = game['away_team'], game['home_team']
    scores = [game.get('away_points'), game.get('home_points')]
    if any(score is None or score < 0 for score in scores):
        return None
    a, ap, aw = _forecast(prediction[away], scores[0], elapsed, remaining)
    b, bp, bw = _forecast(prediction[home], scores[1], elapsed, remaining)
    margins = ap[:, None] - bp[None, :]
    weights = aw[:, None] * bw[None, :]
    win_a = float(weights[margins > 0].sum() + .5 * weights[margins == 0].sum())
    favorite = pregame_metrics['favorite']
    underdog = home if favorite == away else away
    upset = (1 - win_a) if underdog == home else win_a
    threshold = float(pregame_metrics['blowout_probability']['margin'])
    blowout = float(weights[(margins if favorite == away else -margins) >= threshold].sum())
    def probability(value):
        return {f'p{p}': value for p in (5, 10, 25, 50, 75, 90, 95)}
    metrics = {
        'favorite': favorite, 'underdog': underdog,
        'win_probability': {away: probability(win_a), home: probability(1 - win_a)},
        'upset_risk': {'median': upset, 'distribution': probability(upset)},
        'blowout_probability': {'margin': threshold, 'median': blowout, 'distribution': probability(blowout)},
    }
    return {'prediction': {away: a, home: b, 'method': 'gamma_poisson_live'},
            'metrics': metrics, 'away_points': a['mean_pts'], 'home_points': b['mean_pts'],
            'elapsed_minutes': elapsed * 40, 'remaining_minutes': remaining * 40}
