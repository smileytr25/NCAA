"""Fit the late-game possession table (``modeling/late_game.json``) on every ESPN men's college game since 2006.

    python scripts/download_bulk_pbp.py            # once: SportsDataverse's ESPN play-by-play into .local/bulk/pbp
    python scripts/fit_late_game.py [--test-from 2024] [--write]

For every play in the last ten minutes of the 2nd half or an overtime, with the ball known (``modeling.late_game.
possession_after``, the same rule the live feed uses): the margin for the team with the ball, the seconds left in the
period, the strength gap left to play (from the pregame win probability), and whether that team won. Per time
bucket, a probit fit gives the ``edge`` and ``variance`` (see ``modeling.late_game``). Seasons from ``--test-from`` on
are held out: the backtest scores Courtside's win probability with and without the table there, and ESPN's own.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from scipy.optimize import minimize
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modeling import late_game  # noqa: E402
from modeling.win_probability import away_win_probability  # noqa: E402

BULK = ROOT / '.local/bulk/pbp'
COLUMNS = ['game_id', 'game_play_number', 'period_number', 'clock_minutes', 'clock_seconds', 'type_text', 'text',
           'scoring_play', 'team_id', 'home_team_id', 'away_team_id', 'home_score', 'away_score', 'pregame_home_prob',
           'home_win_prob']
GAME_SIGMA = 11.0  # Points: a pregame win probability p means an expected home margin of GAME_SIGMA * z(p).
TEAM_SIGMA = 9.5  # Each team's pregame score spread, for the backtest's priors.
EDGES = [0, 5, 10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 300, 420, 600]


def states(season):
    """One row per play in the last ``BLEND_FROM`` seconds of a period 2+ with the ball known (numpy columns)."""
    frame = pq.read_table(BULK / f'play_by_play_{season}.parquet', columns=COLUMNS).to_pandas()
    frame = frame.sort_values(['game_id', 'game_play_number'])
    out = {key: [] for key in ('game', 'seconds', 'margin', 'drift', 'won', 'period', 'away', 'home', 'ball', 'elapsed',
                               'home_p', 'espn')}
    for game_id, game in frame.groupby('game_id', sort=False):
        last = game.iloc[-1]
        final_home, final_away = last['home_score'], last['away_score']
        p0 = game['pregame_home_prob'].iloc[0]
        if final_home == final_away or not (0 < p0 < 1) or game['period_number'].max() < 2:
            continue
        home_id, away_id = str(last['home_team_id']), str(last['away_team_id'])
        expected_home = GAME_SIGMA * norm.ppf(min(max(p0, 0.01), 0.99))
        ball, period = None, None
        for row in game.itertuples(index=False):
            if row.period_number != period:
                period, ball = row.period_number, None
            team = str(row.team_id).split('.')[0] if row.team_id == row.team_id else ''
            side = 'home' if team == home_id else 'away' if team == away_id else None
            ball = late_game.possession_after(ball, row.type_text, row.text, bool(row.scoring_play), side)
            if period < 2 or ball is None:
                continue
            left = int(row.clock_minutes or 0) * 60 + int(row.clock_seconds or 0)
            if left >= late_game.BLEND_FROM or left <= 0:
                continue
            length = 1200 if period <= 2 else 300
            elapsed = 1200 + (period - 2) * 300 + (length - left) if period > 2 else 2400 - left
            sign = 1 if ball == 'home' else -1
            out['game'].append(game_id)
            out['seconds'].append(left)
            out['margin'].append(sign * (row.home_score - row.away_score))
            out['drift'].append(sign * expected_home * left / 2400)
            out['won'].append((final_home > final_away) == (ball == 'home'))
            out['period'].append(period)
            out['away'].append(row.away_score)
            out['home'].append(row.home_score)
            out['ball'].append(ball)
            out['elapsed'].append(elapsed)
            out['home_p'].append(p0)
            out['espn'].append(row.home_win_prob if row.home_win_prob == row.home_win_prob else np.nan)
    return {key: np.array(values) for key, values in out.items()}


def merge(parts):
    return {key: np.concatenate([part[key] for part in parts]) for key in parts[0]}


def fit_bucket(margin, drift, won):
    """Probit P(won) = Phi((margin + drift + edge) / sqrt(variance)): returns (edge, variance)."""
    x = margin + drift

    def loss(params):
        edge, log_sd = params
        z = (x + edge) / math.exp(log_sd)
        return -np.mean(np.where(won, norm.logcdf(z), norm.logcdf(-z)))
    result = minimize(loss, [0.5, math.log(4.0)], method='Nelder-Mead', options=dict(xatol=1e-4, fatol=1e-7))
    edge, log_sd = result.x
    return float(edge), float(math.exp(2 * log_sd))


def fit(data):
    seconds, edge, variance, counts = [], [], [], []
    for low, high in zip(EDGES, EDGES[1:]):
        mask = (data['seconds'] > low) & (data['seconds'] <= high)
        if mask.sum() < 500:
            continue
        e, v = fit_bucket(data['margin'][mask], data['drift'][mask], data['won'][mask])
        seconds.append(float(np.median(data['seconds'][mask])))
        edge.append(round(e, 3))
        variance.append(round(v, 2))
        counts.append(int(mask.sum()))
    return dict(seconds=seconds, edge=edge, variance=variance, counts=counts)


def priors(home_p):
    expected = GAME_SIGMA * norm.ppf(min(max(home_p, 0.01), 0.99))
    total = 140.0
    make = lambda median: dict(median_pts=median, q10=median - 1.2816 * TEAM_SIGMA, q90=median + 1.2816 * TEAM_SIGMA)
    return make(total / 2 - expected / 2), make(total / 2 + expected / 2)


def backtest(data, fit_table):
    """Log loss and Brier by time left: Courtside without the table, with it, and ESPN's own."""
    rows = []
    for i in range(len(data['game'])):
        prior_away, prior_home = priors(data['home_p'][i])
        args = (prior_away, prior_home, data['away'][i], data['home'][i], data['elapsed'][i], data['period'][i])
        base = away_win_probability(*args)
        late = away_win_probability(*args, ball=data['ball'][i], late=fit_table)
        home_won = data['won'][i] == (data['ball'][i] == 'home')
        rows.append((data['seconds'][i], home_won, 1 - base, 1 - late, data['espn'][i]))
    rows = np.array(rows, dtype=float)

    def score(p, y):
        p = np.clip(p, 1e-4, 1 - 1e-4)
        return -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)), np.mean((p - y) ** 2)
    report = []
    for low, high in ((0, 30), (30, 60), (60, 120), (120, 300), (300, 600), (0, 600)):
        mask = (rows[:, 0] > low) & (rows[:, 0] <= high)
        y = rows[mask, 1]
        has_espn = mask & ~np.isnan(rows[:, 4])
        line = dict(window=f'{low}-{high}s', n=int(mask.sum()))
        for name, column in (('courtside', 2), ('with_ball', 3)):
            line[name] = [round(v, 4) for v in score(rows[mask, column], y)]
        line['espn'] = [round(v, 4) for v in score(rows[has_espn, 4], rows[has_espn, 1])]
        line['with_ball_same_rows'] = [round(v, 4) for v in score(rows[has_espn, 3], rows[has_espn, 1])]
        report.append(line)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--first', type=int, default=2006)
    parser.add_argument('--test-from', type=int, default=2024)
    parser.add_argument('--last', type=int, default=2026)
    parser.add_argument('--write', action='store_true', help='save the fit to modeling/late_game.json')
    args = parser.parse_args(argv)
    train, test = [], []
    for season in range(args.first, args.last + 1):
        if not (BULK / f'play_by_play_{season}.parquet').exists():
            print(f'{season}: not downloaded')
            continue
        part = states(season)
        (test if season >= args.test_from else train).append(part)
        print(f'{season}: {len(part["game"]):,} late-game states')
    table = fit(merge(train))
    print(json.dumps(table))
    for line in backtest(merge(test), table):
        print(line)
    if args.write:
        full = fit(merge(train + test))
        full['source'] = f'ESPN play-by-play {args.first}-{args.last} (SportsDataverse), scripts/fit_late_game.py'
        late_game.TABLE.write_text(json.dumps(full, indent=1) + '\n')
        print(f'wrote {late_game.TABLE}')


if __name__ == '__main__':
    main()
