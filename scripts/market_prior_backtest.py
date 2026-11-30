"""Backtest anchoring the in-game win probability's pregame prior to the betting market.

    python -m scripts.market_prior_backtest [--games 2000]

For every finished game with a cached ESPN play-by-play, a stored pregame forecast and a stored closing consensus
(``market_lines``), the prior's centre moves a share ``w`` of the way from our forecast to the market: the margin
toward minus the away spread, the total toward the market total, each team's spread of outcomes unchanged. Log loss
and Brier score are taken after every score change (and at tipoff alone) for each ``w``.

``w`` is chosen on games from odd-numbered days and reported on even-numbered days, so the number quoted is not the
one the choice was fit on.
"""
import argparse
from contextlib import closing
import gzip
import json
import math
from pathlib import Path

from modeling.win_probability import away_win_probability, score_changes
from utility.db import get_db_connection
from utility.espn_game_summary import _plays, map_sides
from utility.game_assessment_context import _mappings, _rows
from utility.game_broadcasts import alias_index
from utility.game_win_probability import stored_prediction
from utility.market_lines import anchor_priors, lines_for_events, spread_for

CACHE = Path(__file__).resolve().parents[1] / '.local' / 'espn'
WEIGHTS = (0.0, 0.25, 0.5, 0.6, 0.75, 0.9, 1.0)


def anchored(prior_a, prior_h, away_spread, total, w):
    """Both priors moved ``w`` of the way to the market (``utility.market_lines.anchor_priors``)."""
    line = dict(home_team='home', away_team='away', home_spread=-away_spread, total=total)
    teams = anchor_priors({'away': prior_a, 'home': prior_h}, 'away', 'home', line, w)
    return teams['away'], teams['home']


def load(limit):
    games = []
    with closing(get_db_connection()) as connection:
        mappings = _mappings(connection)
        aliases = alias_index(mappings)
        events = {path.name.split('.')[0] for path in CACHE.glob('*.json.gz')}
        rows = _rows(connection, '''SELECT b.source_event_id, b.away_team AS espn_away, b.home_team AS espn_home, g.gameid, g.date,
                                           g.away_team, g.home_team, g.away_points, g.home_points
                                    FROM display_broadcasts b JOIN display_games g ON g.date = b.game_date
                                     AND (g.home_team = b.home_team OR g.away_team = b.away_team)
                                    WHERE b.source = 'espn' AND b.is_final''')
        by_event = {}
        for row in rows:
            if str(row['source_event_id']) in events:
                by_event.setdefault(str(row['source_event_id']), row)
        lines = lines_for_events(connection, by_event)
        for event, row in sorted(by_event.items()):
            line = lines.get(event)
            if not line or line.get('home_spread') is None or row['away_points'] is None:
                continue
            prediction = stored_prediction(connection, dict(row, date=str(row['date'])[:10]), aliases)
            if not prediction or row['away_team'] not in prediction or row['home_team'] not in prediction:
                continue
            payload = json.loads(gzip.decompress((CACHE / f'{event}.json.gz').read_bytes()))
            mapped = map_sides(payload, row['away_team'], row['home_team'], mappings,
                               dict(away_team=row['espn_away'], home_team=row['espn_home']))
            if not mapped:
                continue
            changes = score_changes(_plays(payload), mapped['homeaway'][row['away_team']] == 'away')
            if not changes or (changes[-1]['away'], changes[-1]['home']) != (row['away_points'], row['home_points']):
                continue
            away_spread = spread_for(line, row['away_team'])
            if away_spread is None:
                continue
            games.append(dict(day=int(str(row['date'])[8:10]), priors=(prediction[row['away_team']], prediction[row['home_team']]),
                              away_spread=away_spread, total=line.get('total'), changes=changes,
                              away_won=row['away_points'] > row['home_points']))
            if len(games) >= limit:
                break
    return games


def score(games, w):
    loss = brier = count = tip_loss = 0.0
    for game in games:
        a, h = anchored(*game['priors'], game['away_spread'], game['total'], w)
        outcome = 1.0 if game['away_won'] else 0.0
        tip = min(max(away_win_probability(a, h, 0, 0, 0, 1), 1e-6), 1 - 1e-6)
        tip_loss -= outcome * math.log(tip) + (1 - outcome) * math.log(1 - tip)
        for row in game['changes']:
            p = min(max(away_win_probability(a, h, row['away'], row['home'], row['elapsed'], row['period']), 1e-6), 1 - 1e-6)
            loss -= outcome * math.log(p) + (1 - outcome) * math.log(1 - p)
            brier += (p - outcome) ** 2
            count += 1
    return dict(log_loss=loss / count, brier=brier / count, tip_log_loss=tip_loss / len(games), games=len(games))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--games', type=int, default=4000)
    args = parser.parse_args()
    games = load(args.games)
    fit = [g for g in games if g['day'] % 2]
    test = [g for g in games if not g['day'] % 2]
    print(f'{len(games)} games with a forecast, a closing line and a complete play-by-play '
          f'({len(fit)} to choose w, {len(test)} to report)')
    results = {w: (score(fit, w), score(test, w)) for w in WEIGHTS}
    for w, (a, b) in results.items():
        print(f'w={w:<4}  choose: logloss {a["log_loss"]:.4f} tip {a["tip_log_loss"]:.4f}   '
              f'report: logloss {b["log_loss"]:.4f} brier {b["brier"]:.4f} tip {b["tip_log_loss"]:.4f}')
    best = min(WEIGHTS, key=lambda w: results[w][0]['log_loss'])
    base, chosen = results[0.0][1], results[best][1]
    print(f'Chosen w={best}: held-out log loss {base["log_loss"]:.4f} -> {chosen["log_loss"]:.4f}, '
          f'at tipoff {base["tip_log_loss"]:.4f} -> {chosen["tip_log_loss"]:.4f}')


if __name__ == '__main__':
    main()
