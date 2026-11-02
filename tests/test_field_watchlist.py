import ast
from datetime import date
from pathlib import Path
import unittest
from flask import Flask
from utility.field_watchlist import build_watchlist


class WatchlistTests(unittest.TestCase):
    def data(self):
        return [dict(team=f'Team {i}', conference=f'League {i % 32}', net_rank=i,
                     quad1_wins=0, quad2_wins=0, road_wins=0,
                     quad3_losses=0, quad4_losses=0) for i in range(1, 151)]

    def test_expanded_field_and_bubble(self):
        result = build_watchlist(self.data(), [], {}, '2026-27')
        self.assertEqual(result['projected_count'], 76)
        self.assertEqual(sum(r['status'] == 'Last four in' for r in result['rows']), 4)
        self.assertEqual(sum(r['status'] == 'First four out' for r in result['rows']), 4)
        self.assertEqual(sum(r['status'] == 'Next four out' for r in result['rows']), 4)

    def test_winner_displaces_proxy_without_extra_bid(self):
        result = build_watchlist(self.data(), [], {'League 1': 'Team 129'}, '2026-27')
        self.assertEqual(result['projected_count'], 76)
        self.assertEqual(next(r for r in result['rows'] if r['team'] == 'Team 129')['status'], 'Automatic bid')

    def test_preseason_is_watch_only_and_top100_boundary(self):
        kp = [dict(team=f'Team {i}', kenpom_rank=i) for i in [1, 100, 101]]
        result = build_watchlist([], kp, {}, '2026-27')
        self.assertEqual(len(result['rows']), 2)
        self.assertEqual(result['projected_count'], 0)

    def test_missing_conferences_do_not_create_extra_at_large_bids(self):
        rows = self.data()
        for r in rows:
            r['conference'] = 'One league'
        result = build_watchlist(rows, [], {}, '2026-27')
        self.assertEqual(result['projected_count'], 45)

    def test_resume_and_kenpom_affect_order(self):
        rows = self.data()
        rows[-1]['quad1_wins'] = 50
        result = build_watchlist(rows, [{'team': 'Team 150', 'kenpom_rank': 1}], {}, '2026-27')
        self.assertEqual(result['rows'][0]['team'], 'Team 150')

    def test_endpoint_passes_lock_to_all_sources(self):
        tree = ast.parse(Path('api.py').read_text())
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ('bracket_watchlist', '_watch_kenpom')]
        calls = []
        def query(sql, params, one=False):
            calls.append((sql, params))
            return None if one else []
        app = Flask(__name__)
        ns = dict(app=app, _query=query, _as_of_arg=lambda: date(2026, 11, 1),
                  get_season=lambda d: '2026-27', arizona_today=lambda: date(2026, 11, 1), _logo_sql=lambda x: 'NULL',
                  _canonicalize_rankings=lambda r, **kw: r, date=date, jsonify=lambda r: r)
        exec(compile(ast.Module(body=nodes, type_ignores=[]), 'api.py', 'exec'), ns)
        result = ns['bracket_watchlist']()
        self.assertEqual(result['as_of'], '2026-11-01')
        self.assertEqual(len(calls), 4)
        for sql, params in calls:
            self.assertIn('<=%s', sql)
            self.assertEqual(params[-1], date(2026, 11, 1))
        self.assertEqual(calls[1][1][:2], ('2026-27', '2026-27'))


if __name__ == '__main__':
    unittest.main()
