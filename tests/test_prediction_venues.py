import ast
from contextlib import closing
from datetime import date
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from flask import Flask, jsonify
import pandas as pd

from modeling.game_prediction import (
    MODEL_VERSION, default_prediction, get_or_create_metrics,
    prediction_signature, apply_ranking_perspective,
)


class VenuePredictionTests(unittest.TestCase):
    def test_model_history_corrects_neutral_site_across_alias_and_reversed_order(self):
        from modeling.data import load_history
        history = pd.DataFrame([
            dict(date='2026-11-02', gameid='old-id', season='2026-27', team='Miami (FL)',
                 opponent='Florida', location='home', opponent_location='away'),
            dict(date='2026-11-09', gameid='other-id', season='2026-27', team='Miami (FL)',
                 opponent='North Florida', location='home', opponent_location='away')])
        connection = MagicMock()
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = ('game_broadcasts',)
        cursor.fetchall.side_effect = [[('2026-11-02', 'Florida', 'Miami')],
                                      [('2026-27', 'Miami (FL)'), ('2026-27', 'Florida')]]
        resolve = lambda name: {'Miami': 'Miami (FL)'}.get(name, name)
        with patch('modeling.data.pd.read_sql_query', return_value=history), \
                patch('modeling.data.tournament_game_ids', return_value=set()), \
                patch('scraper.roster_scraper.team_resolver', return_value=resolve):
            corrected = load_history(connection, date(2026, 11, 10))
        self.assertEqual(corrected.iloc[0].location, 'neutral')
        self.assertEqual(corrected.iloc[0].opponent_location, 'neutral')
        self.assertEqual(corrected.iloc[1].location, 'home')

    def test_default_prediction_rewards_home_not_away(self):
        for d1_a, d1_b in [(True, True), (True, False), (False, True)]:
            home = default_prediction('A', 'B', 'home', d1_a, d1_b)
            neutral = default_prediction('A', 'B', 'neutral', d1_a, d1_b)
            away = default_prediction('A', 'B', 'away', d1_a, d1_b)
            self.assertGreater(home['A']['median_pts'], neutral['A']['median_pts'])
            self.assertGreater(neutral['A']['median_pts'], away['A']['median_pts'])

    def test_cached_odds_rejected_when_venue_changes(self):
        home = default_prediction('A', 'B', 'home')
        neutral = default_prediction('A', 'B', 'neutral')
        cached = dict(model_version=MODEL_VERSION, prediction_signature=prediction_signature(home))
        connection = MagicMock()
        connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (cached,)
        self.assertEqual(get_or_create_metrics('A', 'B', '2026-11-02', connection, prediction=home), cached)
        self.assertIsNone(get_or_create_metrics('A', 'B', '2026-11-02', connection, prediction=neutral))

    def test_api_uses_neutral_venue_and_returns_uncached_live_forecast(self):
        app = Flask(__name__)
        tree = ast.parse(Path('api.py').read_text())
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ('game_prediction', '_pregame_forecast')]
        game = dict(gameid='id', date='2026-11-02', away_team='A', home_team='B',
                    away_points=36, home_points=46, away_rank=14, home_rank=1)
        def attach(games):
            games[0].update(neutral_site=True, score_status='in_progress',
                            espn_status_period=1, espn_status_display_clock='0:00')
        metrics = dict(favorite='B', underdog='A', blowout_probability={'margin': 15})
        namespace = dict(app=app, _query=lambda *args, **kwargs: dict(game),
                         _attach_watch_options=attach, _prediction_inputs=lambda _: (None, None, None, None),
                         get_db_connection=MagicMock(), closing=closing, date=date,
                         apply_ranking_perspective=apply_ranking_perspective,
                         jsonify=jsonify, _normalize=lambda x: x,
                         PREDICTION_SAMPLES=6000, PREDICTION_SIMS=60)
        exec(compile(ast.Module(body=nodes, type_ignores=[]), 'api.py', 'exec'), namespace)
        with patch('modeling.data.game_location', return_value='away'), \
                patch('modeling.game_prediction.get_or_create_prediction', return_value=default_prediction('A', 'B')) as predict, \
                patch('modeling.game_prediction.get_or_create_metrics', return_value=metrics), \
                patch('modeling.game_prediction.store_metrics') as store:
            response = app.test_client().get('/api/games/id/prediction')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(predict.call_args.args[3], 'neutral')
        self.assertEqual(response.json['live_prediction']['method'], 'gamma_poisson_live')
        self.assertGreater(response.json['actual']['away_points'], 36)
        self.assertTrue(response.json['actual']['projected'])
        self.assertEqual(response.json['live_projection']['remaining_minutes'], 20)
        self.assertEqual(response.json['actual']['underdog'], 'A')
        store.assert_not_called()


if __name__ == '__main__':
    unittest.main()
