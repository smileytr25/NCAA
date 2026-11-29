"""Backtest the in-game win-probability model: accuracy against volatility.

    python -m scripts.win_probability_backtest [--games 600] [--grid]

Uses every finished game with a cached ESPN play-by-play (``.local/espn``) and a stored pregame forecast. For each
setting it reports:
* log loss and Brier score of the away team's win probability after every score change (lower is better);
* the average move in win probability on a made free throw and on a made basket, overall and by phase;
* the share of single plays that move it 8 points or more.

The two goals pull against each other: a calmer model reacts less to real swings, so a change is only worth it if
accuracy stays about the same.
"""
import argparse
import gzip
import json
import math
from contextlib import closing
from pathlib import Path

from modeling.win_probability import HALF, away_win_probability, score_changes
from utility.db import get_db_connection
from utility.espn_game_summary import _plays, map_sides
from utility.game_assessment_context import _mappings, _prediction_teams, _rows
from utility.game_broadcasts import alias_index
from utility.game_win_probability import stored_prediction

CACHE = Path(__file__).resolve().parents[1] / '.local' / 'espn'


def load_games(limit):
    games = []
    with closing(get_db_connection()) as connection:
        mappings = _mappings(connection)
        aliases = alias_index(mappings)
        events = sorted(path.name.split('.')[0] for path in CACHE.glob('*.json.gz'))
        rows = _rows(connection, '''SELECT b.source_event_id, b.away_team AS espn_away, b.home_team AS espn_home, g.gameid, g.date,
                                           g.away_team, g.home_team, g.away_points, g.home_points
                                    FROM display_broadcasts b JOIN display_games g ON g.date = b.game_date
                                     AND (g.home_team = b.home_team OR g.away_team = b.away_team)
                                    WHERE b.source = 'espn' AND b.is_final''')
        by_event = {}
        for row in rows:
            by_event.setdefault(str(row['source_event_id']), row)
        for event in events:
            row = by_event.get(event)
            if not row or row['away_points'] is None:
                continue
            prediction = stored_prediction(connection, dict(row, date=str(row['date'])[:10]), aliases)
            if not prediction or row['away_team'] not in prediction or row['home_team'] not in prediction:
                continue
            payload = json.loads(gzip.decompress((CACHE / f'{event}.json.gz').read_bytes()))
            listing = dict(away_team=row['espn_away'], home_team=row['espn_home'])
            mapped = map_sides(payload, row['away_team'], row['home_team'], mappings, listing)
            if not mapped:
                continue
            changes = score_changes(_plays(payload), mapped['homeaway'][row['away_team']] == 'away')
            if not changes or (changes[-1]['away'], changes[-1]['home']) != (row['away_points'], row['home_points']):
                continue  # The play-by-play must end at the final score.
            games.append(dict(gameid=row['gameid'], priors=(prediction[row['away_team']], prediction[row['home_team']]),
                              changes=changes, away_won=row['away_points'] > row['home_points']))
            if len(games) >= limit:
                break
    return games


def phase(elapsed, period):
    if period > 2:
        return 'overtime'
    if elapsed < HALF:
        return '1st half'
    return 'last 4 min' if elapsed >= 2 * HALF - 240 else '2nd half'


def evaluate(games, **settings):
    loss = brier = count = 0.0
    moves = {}
    big = total_moves = 0
    for game in games:
        prior_a, prior_h = game['priors']
        previous = away_win_probability(prior_a, prior_h, 0, 0, 0, 1, **settings)
        last = (0, 0)
        for row in game['changes']:
            p = away_win_probability(prior_a, prior_h, row['away'], row['home'], row['elapsed'], row['period'], **settings)
            clipped = min(max(p, 1e-6), 1 - 1e-6)
            outcome = 1.0 if game['away_won'] else 0.0
            loss -= outcome * math.log(clipped) + (1 - outcome) * math.log(1 - clipped)
            brier += (p - outcome) ** 2
            count += 1
            points = (row['away'] - last[0]) + (row['home'] - last[1])
            kind = 'free throw' if points == 1 else 'basket' if points in (2, 3) else None
            if kind:
                key = (kind, phase(row['elapsed'], row['period']))
                moves.setdefault(key, []).append(abs(p - previous))
                moves.setdefault((kind, 'all'), []).append(abs(p - previous))
                total_moves += 1
                big += abs(p - previous) >= 0.08
            previous, last = p, (row['away'], row['home'])
    mean = {key: sum(values) / len(values) for key, values in moves.items()}
    return dict(log_loss=loss / count, brier=brier / count, moves=mean, big_share=big / max(1, total_moves), points=int(count))


def report(name, result):
    m = result['moves']
    cell = lambda kind, ph: f"{100 * m.get((kind, ph), float('nan')):4.1f}"
    print(f"{name:<34} logloss {result['log_loss']:.4f}  brier {result['brier']:.4f}  "
          f"FT {cell('free throw', 'all')} (1H {cell('free throw', '1st half')} 2H {cell('free throw', '2nd half')} last4 {cell('free throw', 'last 4 min')})  "
          f"FG {cell('basket', 'all')} (1H {cell('basket', '1st half')} last4 {cell('basket', 'last 4 min')})  "
          f"8pt+ {100 * result['big_share']:.1f}%")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--games', type=int, default=600)
    parser.add_argument('--grid', action='store_true')
    args = parser.parse_args()
    games = load_games(args.games)
    print(f'{len(games)} games')
    report('current', evaluate(games))
    if args.grid:
        for weight in (1, 2, 4, 8):
            for lump in (1.75, 2.25, 2.75):
                report(f'prior_weight {weight} lump {lump}', evaluate(games, prior_weight=weight, lump=lump))


if __name__ == '__main__':
    main()
