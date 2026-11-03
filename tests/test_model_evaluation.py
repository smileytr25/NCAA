from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import MagicMock

from utility.model_evaluation import archive_pregame, evaluate


def distribution(median):
    return dict(median_pts=median, q5=median-20, q10=median-15, q25=median-8,
                q75=median+8, q90=median+15, q95=median+20)


def forecast(day, a=80, b=70, verified=False):
    return dict(game_date=day, verified_pregame=verified,
                prediction_json={'A': distribution(a), 'B': distribution(b),
                                 'method': 'opponent_adjusted', 'data_through': '2026-10-31'})


class ModelEvaluationTests(unittest.TestCase):
    def test_confusion_matrix_distribution_errors_and_cumulative_dates(self):
        games, forecasts = [], []
        for i, (pa, pb, a, b) in enumerate([(80,70,82,68), (80,70,60,75), (60,70,75,65), (60,70,60,80)]):
            day = f'2026-11-0{i+1}'
            games.append(dict(date=day, gameid=str(i), away_team='A', home_team='B', away_points=a,
                              home_points=b, away_rank=20, home_rank=5))
            forecasts.append(forecast(day, pa, pb))
        result = evaluate(games, forecasts, [])
        s = result['summary']
        for key in ('true_positive', 'false_positive', 'false_negative', 'true_negative'):
            self.assertEqual(s[key], 1)
        for key in ('winner_accuracy', 'upset_accuracy', 'upset_precision', 'upset_recall', 'upset_f1'):
            self.assertEqual(s[key], .5)
        self.assertEqual(s['score_mae'], 59 / 8)
        self.assertEqual(s['score_bias'], -5 / 8)
        self.assertEqual(s['coverage50'], 5 / 8)
        self.assertEqual(s['coverage80'], 7 / 8)
        self.assertEqual(s['coverage90'], 1)
        self.assertEqual([r['games'] for r in result['trend']], [1, 2, 3, 4])
        self.assertEqual([r['games'] for r in result['daily_trend']], [1, 1, 1, 1])
        self.assertEqual(sum(r['count'] for r in result['percentile_bins']), 8)

    def test_undefined_metrics_are_null_not_zero(self):
        self.assertIsNone(evaluate([], [], [])['summary']['winner_accuracy'])
        game = dict(date='2026-11-01', gameid='g', away_team='A', home_team='B', away_points=60, home_points=70)
        result = evaluate([game], [forecast(game['date'], 70, 70)], [])['summary']
        self.assertEqual(result['winner_picks'], 0)
        self.assertEqual(result['upset_games'], 0)
        self.assertIsNone(result['upset_precision'])

    def test_verified_forecast_wins_over_retrospective_and_source_orientation(self):
        canonical = dict(date='2026-11-01', gameid='box', away_team='A', home_team='Beta',
                         away_points=80, home_points=70)
        espn = dict(canonical, gameid='espn', away_points=81, score_source='espn')
        old = forecast(canonical['date'], 50, 100)
        verified = forecast(canonical['date'], 80, 70, True)
        mapping = [dict(source_name='B', canonical_name='Beta')]
        result = evaluate([canonical, espn], [old, verified], mapping)
        self.assertEqual(result['summary']['games'], 1)
        self.assertEqual(result['summary']['score_mae'], 0)
        self.assertEqual(result['verified_games'], 1)
        self.assertEqual(evaluate([canonical], [old], mapping, 'pregame')['summary']['games'], 0)
        reverse = dict(canonical, away_team='Beta', home_team='A', away_points=70, home_points=80)
        self.assertEqual(evaluate([reverse], [verified], mapping)['summary']['score_mae'], 0)

    def test_exclude_live_lookahead_malformed_and_unfinished(self):
        g = dict(date='2026-11-01', gameid='g', away_team='A', home_team='B', away_points=80, home_points=70)
        live = forecast(g['date']); live['prediction_json']['method'] = 'gamma_poisson_live'
        future = forecast(g['date']); future['prediction_json']['data_through'] = '2026-11-01'
        malformed = forecast(g['date']); malformed['prediction_json']['A']['q5'] = 1000
        result = evaluate([g], [live, future, malformed], [])
        self.assertEqual(result['summary']['games'], 0)
        self.assertEqual(result['excluded'], dict(live_forecast=1, lookahead=1, invalid=1))
        self.assertEqual(evaluate([dict(g, home_points=None)], [forecast(g['date'])], [])['completed_games'], 0)

    def test_archive_only_records_before_tipoff_without_scores(self):
        connection = MagicMock()
        game = dict(gameid='g', date='2026-11-01', away_team='A', home_team='B',
                    espn_scheduled_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat())
        archive_pregame(connection, game, forecast(game['date'])['prediction_json'])
        connection.commit.assert_called_once()
        sql = connection.cursor.return_value.__enter__.return_value.execute.call_args.args[0]
        self.assertIn('ON CONFLICT DO NOTHING', sql)
        connection.reset_mock()
        archive_pregame(connection, dict(game, away_points=0), {})
        connection.commit.assert_not_called()
        archive_pregame(connection, dict(game, espn_scheduled_at='2020-01-01T00:00:00Z'), {})
        connection.commit.assert_not_called()


if __name__ == '__main__':
    unittest.main()
