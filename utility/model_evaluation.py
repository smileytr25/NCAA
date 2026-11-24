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


def evaluate(games, forecasts, mappings, cohort='all'):
    """Match by date and both teams, honoring aliases and reversed designation."""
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
                   away_points=actual_a, home_points=actual_b, away_median=med_a, home_median=med_b,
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
                recent_games=list(reversed(rows[-25:])))
