"""Who has the ball, and what it's worth late in a game.

The win probability model (``modeling.win_probability``) counts points: it knows each team's scoring rate and the
score, not who has the ball or that the trailing team will foul. In the last minutes those decide games: up one with
the ball and 20 seconds left is nothing like up one without it.

``possession_after`` reads one ESPN play and says who has the ball after it. The same rule runs on the live feed
(``utility.pivot_live``) and on the bulk history it was fit on (``scripts/fit_late_game.py``: every ESPN men's
college game since 2006, from SportsDataverse), so the model sees in a game exactly what it learned from.

``LATE_GAME`` is the fit: at ``s`` seconds left in a period, the team with the ball wins as if its margin were
``margin + edge`` with variance ``variance`` (a normal on the final margin), on top of the strength difference the
count model already carries. ``adjust`` swaps those in over the last ``WINDOW`` seconds, blending in from
``BLEND_FROM``.
"""
import json
from bisect import bisect_left
from pathlib import Path

WINDOW = 300  # The last five minutes of a half or overtime.
BLEND_FROM = 600  # From ten minutes out, blend toward the late-game numbers.
TABLE = Path(__file__).with_name('late_game.json')

_SHOTS = ('jumpshot', 'layupshot', 'dunkshot', 'tipshot', 'hookshot', 'shot')


def possession_after(current, play_type, text, made, side):
    """Who has the ball ('away', 'home') after this play, or None while it's loose (a missed shot, a jump ball).

    ``current`` is who had it before; ``side`` is the play's team. A made basket or a made free throw hands it to the
    other team (if another free throw follows, that play puts it back). Rebounds, steals and jump balls give it to
    the play's team; turnovers and fouls (other than technicals) to the other team.
    """
    kind = str(play_type or '').lower().replace(' ', '')
    lower = str(text or '').lower()
    other = {'away': 'home', 'home': 'away'}.get(side)
    if 'freethrow' in kind or 'free throw' in lower:
        return other if made else None
    if 'rebound' in kind:
        return side or current
    if 'steal' in kind:
        return side or current
    if 'turnover' in kind:
        return other or current
    if 'foul' in kind:
        if 'technical' in kind or 'technical' in lower:
            return current
        return other or current
    if kind == 'jumpball' or kind.startswith('jumpball'):
        return side if 'won by' in lower and side else None
    if any(word in kind for word in _SHOTS):
        return other if made else None
    if kind in ('endperiod', 'endgame', 'endofperiod'):
        return None
    return current


_table = None


def table():
    """The fitted ``{seconds: [...], edge: [...], variance: [...]}`` (seconds ascending), or None before a fit."""
    global _table
    if _table is None:
        try:
            _table = json.loads(TABLE.read_text())
        except (OSError, ValueError):
            _table = {}
    return _table or None


def at(seconds_left, fit=None):
    """``(edge, variance)`` at ``seconds_left``, interpolated along the fit."""
    fit = fit or table()
    xs = fit['seconds']
    if seconds_left <= xs[0]:
        return fit['edge'][0], fit['variance'][0]
    if seconds_left >= xs[-1]:
        return fit['edge'][-1], fit['variance'][-1]
    i = bisect_left(xs, seconds_left)
    share = (seconds_left - xs[i - 1]) / (xs[i] - xs[i - 1])
    return tuple(column[i - 1] + share * (column[i] - column[i - 1]) for column in (fit['edge'], fit['variance']))


def adjust(margin, variance, seconds_left, ball, fit=None):
    """The away margin's mean and variance with who has the ball counted in (``ball``: 'away', 'home' or None).

    Outside the last ``BLEND_FROM`` seconds, or with no fit, they come back unchanged. With the ball loose, only the
    late-game variance applies.
    """
    fit = fit or table()
    if not fit or seconds_left is None or seconds_left >= BLEND_FROM or seconds_left <= 0:
        return margin, variance
    edge, late_variance = at(seconds_left, fit)
    weight = 1.0 if seconds_left <= WINDOW else (BLEND_FROM - seconds_left) / (BLEND_FROM - WINDOW)
    sign = 1 if ball == 'away' else -1 if ball == 'home' else 0
    return margin + weight * sign * edge, (1 - weight) * variance + weight * late_variance
