"""Win probability through a game, from the pregame forecast and the running score.

The scoring-rate update is the live projection's (``modeling.live_projection``):
each team's pregame score distribution is a Gamma prior on its scoring rate, and
points so far over time elapsed update it. Remaining points are then
approximated as normal, with variance ``SCORING_LUMP`` times the mean (points
arrive in twos and threes, not one at a time) plus the rate's own uncertainty.
The chance the away team finishes ahead is read off the margin. A tie at the
end of regulation reads 50%; overtime periods restart the clock at five minutes.

Both constants were chosen on finished games with a stored pregame forecast
and a cached play-by-play. ``SCORING_LUMP`` = 1.75 (838 games): log loss 0.297
against 0.300 for a pure Poisson count, 0.146 against 0.153 in the last four
minutes. ``LAST_POSSESSION_VARIANCE`` = 3 (986 games): without it the spread
vanishes as the clock runs out and a three-point deficit with six seconds left
reads 0%; with it, last-minute log loss falls from 0.087 to about 0.082. It is a
count model, not a possession model: it does not know who has the ball or about
late fouling.

``PRIOR_WEIGHT`` = 32 (``scripts/win_probability_backtest.py``, 836 games): with the pregame scoring rate counted as
a single game of evidence, a few early baskets moved the projected rate for the rest of the game, so every score
swung the chart. Weighting the forecast 32 times as heavily is both calmer and more accurate: on 236 held-out games
log loss fell from 0.269 to 0.254 and the share of baskets moving win probability 8+ points from 18% to 10%.
Accuracy keeps improving slightly toward never updating the rate at all; 32 keeps a little in-game learning.
"""
import math

from scipy.stats import norm

HALF, OVERTIME = 1200, 300
SCORING_LUMP = 1.75
LAST_POSSESSION_VARIANCE = 3.0  # Margin variance never drops below this while time remains.
PRIOR_WEIGHT = 32.0  # How strongly the pregame forecast resists the score so far (see _remaining).


def elapsed_seconds(period, clock_left):
    """Seconds since tipoff for a play in ``period`` with ``clock_left`` seconds on the clock."""
    if period <= 2:
        return (period - 1) * HALF + (HALF - clock_left)
    return 2 * HALF + (period - 3) * OVERTIME + (OVERTIME - clock_left)


def _period_end(period):
    return 2 * HALF if period <= 2 else 2 * HALF + (period - 2) * OVERTIME


def score_changes(plays, away_side):
    """``plays`` from ``utility.espn_game_summary._plays``; ``away_side`` is True when ESPN's away is our away.

    Returns one row per score change, in feed order: elapsed seconds, period, both scores, the play's text.
    """
    rows, last = [], (0, 0)
    for play in plays:
        if play.get('seconds') is None or play['period'] < 1:
            continue
        away, home = (play['away'], play['home']) if away_side else (play['home'], play['away'])
        if (away, home) == last:
            # ESPN sometimes logs a substitution with the new score before the basket itself: label the point with the basket.
            if rows and play.get('made') and not rows[-1]['scoring']:
                rows[-1].update(text=play.get('text') or '', scoring=True)
            continue
        clock = min(play['seconds'], HALF if play['period'] <= 2 else OVERTIME)
        elapsed = elapsed_seconds(play['period'], clock)
        if rows and elapsed < rows[-1]['elapsed']:
            elapsed = rows[-1]['elapsed']  # The feed's own order wins over a stray clock value.
        rows.append(dict(elapsed=elapsed, period=play['period'], away=away, home=home, text=play.get('text') or '',
                         scoring=bool(play.get('made'))))
        last = (away, home)
    return rows


def _remaining(prior, score, played, left, lump=None, prior_weight=None):
    """Mean and variance of a team's remaining points (pregame Gamma prior updated by its score so far).

    ``prior_weight`` scales how many games' worth of evidence the pregame forecast counts for: above 1, the
    scoring-rate estimate moves less with each basket.
    """
    lump = SCORING_LUMP if lump is None else lump
    prior_weight = PRIOR_WEIGHT if prior_weight is None else prior_weight
    mu = float(prior['median_pts'])
    sigma = (float(prior['q90']) - float(prior['q10'])) / 2.5631031311
    if not math.isfinite(mu) or mu <= 0 or not math.isfinite(sigma):
        raise ValueError('Invalid pregame distribution')
    rate_variance = max(sigma ** 2 - mu, mu * 0.01) / prior_weight
    alpha, beta = mu ** 2 / rate_variance + score, mu / rate_variance + played
    mean = left * alpha / beta
    return mean, lump * mean + left ** 2 * alpha / beta ** 2


def away_win_probability(prior_away, prior_home, away, home, elapsed, period, lump=None, prior_weight=None, floor=None,
                         ball=None, late=None):
    """Chance the away team wins from this score at ``elapsed`` seconds into ``period``.

    ``ball`` ('away', 'home', or 'loose') counts who has the ball over the last minutes of the 2nd half and overtime
    (``modeling.late_game``, fit on every game since 2006); left out, the model is the plain count model. ``late``
    overrides the fitted table (for backtests).
    """
    end = _period_end(period)
    if elapsed >= end and away != home:
        return 1.0 if away > home else 0.0
    # Game units: one regulation game is 1.0.
    played, left = elapsed / (2 * HALF), max(0, end - elapsed) / (2 * HALF)
    a_mean, a_var = _remaining(prior_away, away, played, left, lump, prior_weight)
    h_mean, h_var = _remaining(prior_home, home, played, left, lump, prior_weight)
    margin, variance = away - home + a_mean - h_mean, a_var + h_var
    if ball is not None and period >= 2:
        from modeling.late_game import adjust
        margin, variance = adjust(margin, variance, end - elapsed, ball, late)
    if left > 0:
        variance = max(variance, LAST_POSSESSION_VARIANCE if floor is None else floor)
    if variance <= 0:
        return 0.5 if margin == 0 else float(margin > 0)
    return float(norm.cdf(margin / math.sqrt(variance)))


def win_probability_series(prediction, away_team, home_team, changes, final=False, swings=3):
    """The away team's win probability at tipoff and after each score change.

    ``prediction`` maps each team to its pregame distribution (median_pts, q10, q90 at least).
    Returns ``None`` when there is nothing to plot.
    """
    prior_away, prior_home = prediction.get(away_team), prediction.get(home_team)
    if not prior_away or not prior_home:
        return None
    points = [dict(t=0, p=round(away_win_probability(prior_away, prior_home, 0, 0, 0, 1), 4), a=0, h=0, text='Tipoff')]
    for row in changes:
        p = away_win_probability(prior_away, prior_home, row['away'], row['home'], row['elapsed'], row['period'])
        points.append(dict(t=row['elapsed'], p=round(p, 4), a=row['away'], h=row['home'], text=row['text'][:120]))
    if final and changes:
        last = changes[-1]
        if last['away'] != last['home']:
            end = _period_end(last['period'])
            points.append(dict(t=end, p=1.0 if last['away'] > last['home'] else 0.0, a=last['away'], h=last['home'], text='Final'))
    if len(points) < 2:
        return None
    moves = sorted(((abs(b['p'] - a['p']), i) for i, (a, b) in enumerate(zip(points, points[1:]), start=1)
                    if b['text'] != 'Final'), reverse=True)
    periods = max(2, changes[-1]['period'] if changes else 2)
    return dict(away=away_team, home=home_team, points=points,
                game_seconds=_period_end(periods), periods=periods,
                pregame=points[0]['p'], swings=[i for _, i in moves[:swings]],
                method='gamma_normal_score_changes')
