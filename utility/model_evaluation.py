"""Evaluate saved pregame distributions without fitting to final results."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import math

from psycopg2.extras import Json
from utility.game_broadcasts import alias_index, name_key

QUANTILES = [('q5', .05), ('q10', .1), ('q25', .25), ('median_pts', .5),
             ('q75', .75), ('q90', .9), ('q95', .95)]


def archive_ready(connection):
    """True when the snapshot has the verified pregame archive table."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='model_prediction_archive'")
        return cursor.fetchone() is not None


def archive_pregame(connection, game, prediction):
    scheduled = game.get('espn_scheduled_at')
    if not scheduled or game.get('away_points') is not None or game.get('home_points') is not None:
        return
    scheduled = datetime.fromisoformat(str(scheduled).replace('Z', '+00:00'))
    if scheduled.tzinfo is None or scheduled <= datetime.now(timezone.utc):
        return
    pair = '|'.join(sorted((name_key(game['away_team']), name_key(game['home_team']))))
    with connection.cursor() as cursor:
        cursor.execute("""INSERT INTO model_prediction_archive
            (game_date,pair_key,gameid,away_team,home_team,model_version,scheduled_at,prediction_json)
            SELECT %s,%s,%s,%s,%s,%s,%s,%s WHERE clock_timestamp() < %s
            ON CONFLICT DO NOTHING""", (game['date'], pair, game['gameid'], game['away_team'],
            game['home_team'], prediction.get('model_version', 'unknown'), scheduled, Json(prediction), scheduled))
    connection.commit()


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def summarize(rows):
    errors = [error for row in rows for error in row['errors']]
    count = len(errors)
    picks = [r for r in rows if r['winner_correct'] is not None]
    ranked = [r for r in rows if r['predicted_upset'] is not None]
    tp = sum(r['predicted_upset'] and r['actual_upset'] for r in ranked)
    fp = sum(r['predicted_upset'] and not r['actual_upset'] for r in ranked)
    fn = sum(not r['predicted_upset'] and r['actual_upset'] for r in ranked)
    tn = len(ranked) - tp - fp - fn
    precision, recall = _ratio(tp, tp + fp), _ratio(tp, tp + fn)
    return dict(games=len(rows), team_scores=count, winner_picks=len(picks),
                winner_correct=sum(r['winner_correct'] for r in picks),
                winner_accuracy=_ratio(sum(r['winner_correct'] for r in picks), len(picks)),
                upset_games=len(ranked), upset_accuracy=_ratio(tp + tn, len(ranked)),
                upset_precision=precision, upset_recall=recall, upset_f1=_ratio(2 * tp, 2 * tp + fp + fn),
                true_positive=tp, false_positive=fp, false_negative=fn, true_negative=tn,
                score_mae=_ratio(sum(abs(e) for e in errors), count),
                score_rmse=math.sqrt(sum(e * e for e in errors) / count) if count else None,
                score_bias=_ratio(sum(errors), count),
                coverage50=_ratio(sum(r['covered50'] for r in rows), count),
                coverage80=_ratio(sum(r['covered80'] for r in rows), count),
                coverage90=_ratio(sum(r['covered90'] for r in rows), count),
                interval_width80=_ratio(sum(r['width80'] for r in rows), count),
                interval_score80=_ratio(sum(r['interval_score80'] for r in rows), count),
                pinball_loss=_ratio(sum(r['pinball_loss'] for r in rows), count * len(QUANTILES)))


def evaluate(games, forecasts, mappings, cohort='all', lines=()):
    """Match by date and both teams, honoring aliases and reversed designation.

    ``lines`` are ``(game_date, consensus)`` pairs (``utility.market_lines.consensus``: home_team, home_spread, total);
    each graded game with one gets ``row['market']`` and the result a ``market`` summary (``market_summary``).
    """
    aliases = alias_index(mappings)
    # Resolve complete alias components, not approximate school-name similarity.
    def canonical(name):
        todo, seen = [name_key(name)], set()
        while todo:
            key = todo.pop()
            if key in seen:
                continue
            seen.add(key)
            todo.extend(aliases.get(key, set()) - seen)
        return min(seen)
    def pair(day, a, b):
        return (str(day)[:10], tuple(sorted((canonical(a), canonical(b)))))
    results = {}
    for game in games:
        if game.get('away_points') is None or game.get('home_points') is None or game['away_points'] == game['home_points']:
            continue
        key = pair(game['date'], game['away_team'], game['home_team'])
        # Sports Reference supersedes ESPN for the same matchup/date.
        if key not in results or game.get('score_source') != 'espn':
            results[key] = game
    selected = {}
    excluded = Counter()
    for forecast in forecasts:
        try:
            p = forecast['prediction_json']
            p = json.loads(p) if isinstance(p, str) else p
            if not isinstance(p, dict):
                raise ValueError('forecast must be an object')
            if p.get('method') == 'gamma_poisson_live':
                excluded['live_forecast'] += 1
                continue
            teams = [t for t, value in p.items() if isinstance(value, dict) and 'median_pts' in value]
            if len(teams) != 2:
                raise ValueError('two teams required')
            key = pair(forecast['game_date'], *teams)
            if key not in results:
                continue
            through = p.get('data_through')
            if through and str(through)[:10] >= key[0]:
                excluded['lookahead'] += 1
                continue
            verified = forecast.get('verified_pregame') in (True, 1)
            if cohort == 'pregame' and not verified:
                continue
            for team in teams:
                values = [float(p[team][k]) for k, _ in QUANTILES]
                if not all(math.isfinite(v) for v in values) or values != sorted(values):
                    raise ValueError('invalid quantiles')
            if key not in selected or (verified and not selected[key][0].get('verified_pregame')):
                selected[key] = (forecast, p, teams)
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            excluded['invalid'] += 1
    by_pair = {}
    for day, line in lines or ():
        if line and line.get('home_team') and line.get('away_team'):
            by_pair[pair(day, line['away_team'], line['home_team'])] = line
    rows = []
    bins = [0] * 8
    for key, (forecast, prediction, teams) in selected.items():
        game = results[key]
        first = next(t for t in teams if canonical(t) == canonical(game['away_team']))
        second = next(t for t in teams if canonical(t) == canonical(game['home_team']))
        a, b = prediction[first], prediction[second]
        actual_a, actual_b = float(game['away_points']), float(game['home_points'])
        med_a, med_b = float(a['median_pts']), float(b['median_pts'])
        predicted_a = None if med_a == med_b else med_a > med_b
        winner_correct = None if predicted_a is None else predicted_a == (actual_a > actual_b)
        def rank(value):
            try:
                result = float(value)
                return result if result > 0 and math.isfinite(result) else math.inf
            except (TypeError, ValueError):
                return math.inf
        rank_a, rank_b = rank(game.get('away_rank')), rank(game.get('home_rank'))
        ranked = rank_a != rank_b and predicted_a is not None
        actual_upset = ((actual_a > actual_b) == (rank_a > rank_b)) if ranked else None
        predicted_upset = (predicted_a == (rank_a > rank_b)) if ranked else None
        row = dict(date=key[0], gameid=game['gameid'], away_team=game['away_team'], home_team=game['home_team'],
                   score_source=game.get("score_source"), away_points=actual_a, home_points=actual_b, away_median=med_a, home_median=med_b,
                   errors=[med_a - actual_a, med_b - actual_b], winner_correct=winner_correct,
                   predicted_upset=predicted_upset, actual_upset=actual_upset,
                   verified_pregame=forecast.get('verified_pregame') in (True, 1),
                   method=prediction.get('method', 'unknown'), model_version=prediction.get('model_version', 'unknown'),
                   covered50=0, covered80=0, covered90=0, width80=0, interval_score80=0, pinball_loss=0)
        for dist, actual in [(a, actual_a), (b, actual_b)]:
            for level, low, high in [('50', 'q25', 'q75'), ('80', 'q10', 'q90'), ('90', 'q5', 'q95')]:
                row['covered' + level] += float(dist[low]) <= actual <= float(dist[high])
            low, high = float(dist['q10']), float(dist['q90'])
            row['width80'] += high - low
            row['interval_score80'] += high - low + 10 * max(low - actual, 0) + 10 * max(actual - high, 0)
            for k, q in QUANTILES:
                error = actual - float(dist[k])
                row['pinball_loss'] += max(q * error, (q - 1) * error)
            bins[sum(actual > float(dist[k]) for k, _ in QUANTILES)] += 1
        line = by_pair.get(key)
        if line:
            row['market'] = market_row(row, line, canonical(line['home_team']) == canonical(game['away_team']))
        rows.append(row)
    rows.sort(key=lambda r: (r['date'], r['gameid']))
    by_day = defaultdict(list)
    for row in rows:
        by_day[row['date']].append(row)
    cumulative, daily, running = [], [], []
    for day, day_rows in sorted(by_day.items()):
        running.extend(day_rows)
        cumulative.append(dict(date=day, **summarize(running)))
        daily.append(dict(date=day, **summarize(day_rows)))
    summary = summarize(rows)
    return dict(summary=summary, trend=cumulative, daily_trend=daily,
                completed_games=len(results), uncovered_games=len(results) - len(rows),
                verified_games=sum(r['verified_pregame'] for r in rows),
                retrospective_games=sum(not r['verified_pregame'] for r in rows),
                excluded=dict(excluded), methods=dict(Counter(r['method'] for r in rows)),
                percentile_bins=[dict(label=label, count=count, expected=expected)
                    for label, count, expected in zip(['<5', '5–10', '10–25', '25–50', '50–75', '75–90', '90–95', '>95'], bins,
                                                     [.05, .05, .15, .25, .25, .15, .05, .05])],
                recent_games=list(reversed(rows[-25:])), market=market_summary(rows) if by_pair else None)


EDGE = 3.0  # Points of disagreement with the closing spread that count as "the model had a view".


def market_row(row, line, flipped):
    """The closing line for one graded game, in its away team's terms. ``flipped``: the line's home is our away."""
    home_spread = line.get('home_spread')
    away_spread = None if home_spread is None else (home_spread if flipped else -home_spread)
    return dict(away_spread=away_spread, total=line.get('total'),
                providers=line.get('providers'), books=line.get('books'))


def market_summary(rows):
    """Courtside against the closing market on the same games: errors, against the spread, and on the total.

    Margins are away minus home. A pick against the spread is the side our median margin favors relative to the
    line; a game landing exactly on the line is a push. ``edge_*`` repeat the record for games where we disagreed
    with the line by ``EDGE`` points or more.
    """
    games = [r for r in rows if r.get('market') and r['market'].get('away_spread') is not None]
    if not games:
        return dict(games=0)
    model_err, market_err, closer = [], [], 0
    ats = Counter()
    edge = Counter()
    totals = Counter()
    total_model_err, total_market_err = [], []
    for r in games:
        actual = r['away_points'] - r['home_points']
        model = r['away_median'] - r['home_median']
        market = -r['market']['away_spread']
        model_err.append(abs(model - actual))
        market_err.append(abs(market - actual))
        closer += abs(model - actual) < abs(market - actual)
        if model != market:
            result = 'push' if actual == market else 'win' if (model > market) == (actual > market) else 'loss'
            ats[result] += 1
            if abs(model - market) >= EDGE:
                edge[result] += 1
        line_total = r['market'].get('total')
        if line_total is not None:
            actual_total = r['away_points'] + r['home_points']
            model_total = r['away_median'] + r['home_median']
            total_model_err.append(abs(model_total - actual_total))
            total_market_err.append(abs(line_total - actual_total))
            if model_total != line_total:
                totals['push' if actual_total == line_total else 'win' if (model_total > line_total) == (actual_total > line_total) else 'loss'] += 1

    def mean(values):
        return sum(values) / len(values) if values else None

    def record(counter):
        decided = counter['win'] + counter['loss']
        return dict(wins=counter['win'], losses=counter['loss'], pushes=counter['push'],
                    pct=counter['win'] / decided if decided else None)

    return dict(games=len(games), model_margin_mae=mean(model_err), market_margin_mae=mean(market_err),
                model_closer_share=closer / len(games), against_spread=record(ats), edge_games=record(edge),
                edge_points=EDGE, totals=record(totals), model_total_mae=mean(total_model_err),
                market_total_mae=mean(total_market_err))
