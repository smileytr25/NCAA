"""Exercise the real route without importing database-dependent API startup."""
import ast
from datetime import date
import gzip
import json
from pathlib import Path
import unittest

from flask import Flask, Response, jsonify, request
from utility.march_lab_cache import SnapshotCache


class MarchLabApiTests(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        self.builds = []
        def payload(cutoff, film_search, film_team, film_exclude):
            self.builds.append((str(cutoff), film_search, film_team, film_exclude))
            return dict(season='2026-27', as_of=str(cutoff), film_candidates=[dict(gameid='one')])
        tree = ast.parse(Path('api.py').read_text())
        route = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'march_lab')
        context = dict(app=app, request=request, jsonify=jsonify, Response=Response, gzip=gzip, json=json,
                       _as_of_arg=lambda: date.fromisoformat(request.args.get('as_of', '2026-11-07')),
                       arizona_today=lambda: date(2026, 11, 8), _march_lab_payload=payload,
                       _march_lab_snapshots=SnapshotCache())
        exec(compile(ast.Module(body=[route], type_ignores=[]), 'api.py', 'exec'), context)
        self.client = app.test_client()

    def test_compressed_and_plain_responses_reuse_snapshot_and_keep_date_revision_isolation(self):
        response = self.client.get('/api/march-lab', headers={'Accept-Encoding': 'gzip'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Content-Encoding'], 'gzip')
        packed = json.loads(gzip.decompress(response.data))
        response = self.client.get('/api/march-lab')
        self.assertEqual(response.get_json(), packed)
        self.assertIn('Accept-Encoding', response.headers['Vary'])
        self.assertEqual(len(self.builds), 1)
        self.client.get('/api/march-lab?espn_revision=new-finals')
        self.client.get('/api/march-lab?as_of=2026-11-06')
        self.assertEqual(len(self.builds), 3)

    def test_bad_exclusions_fail_before_building_and_legacy_exclusions_still_work(self):
        for value in ('bad json', '{}', '[123]', 'null'):
            response = self.client.get('/api/march-lab', query_string={'film_exclude': value})
            self.assertEqual(response.status_code, 400)
        self.assertEqual(self.builds, [])
        self.client.get('/api/march-lab', query_string={'film_exclude': '["game:one"]'})
        self.assertEqual(self.builds[0][3], ['game:one'])
