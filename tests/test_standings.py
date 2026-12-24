import ast
from datetime import date
from pathlib import Path
import unittest

from flask import Flask, request
from utility.standings import build_standings, team_resolver


class StandingsTests(unittest.TestCase):
    def setUp(self):
        self.directory = [dict(team=team, conference=conf, logo_url=team + '.png')
                          for team, conf in [('Iowa State', 'Big 12'), ('Kansas', 'Big 12'),
                                             ('Duke', 'ACC'), ('Idle', 'ACC')]]
        self.aliases = [dict(source_name='ISU', canonical_name='Iowa State')]

    def game(self, away='Iowa St.', home='Kansas', **kwargs):
        return dict(gameid='one', date='2026-11-03', season='2026-27',
                    away_team=away, home_team=home, away_points=80, home_points=70, **kwargs)

    def test_season_cutoff_and_conference_records(self):
        games = [self.game(), dict(self.game(), date='2025-11-03', season='2025-26'),
                 dict(self.game(), date='2026-11-08'),
                 dict(self.game('Duke', 'Kansas'), gameid='two', date='2026-11-04')]
        result = {r['team']: r for r in build_standings(
            self.directory, games, [], self.aliases, '2026-27', date(2026, 11, 7))}
        self.assertEqual((result['Kansas']['wins'], result['Kansas']['losses']), (0, 2))
        self.assertEqual(result['Kansas']['conference_losses'], 1)
        self.assertEqual(result['Duke']['conference_wins'], 0)
        self.assertEqual(result['Idle']['wins'], 0)
        self.assertEqual(result['Iowa State']['wins'], 1)

    def test_espn_final_counts_once_and_canonical_score_wins(self):
        final = dict(self.game('Kansas', 'ISU'), away_points=90, home_points=70,
                     score_source='espn', score_status='final')
        live = dict(self.game('Duke', 'Kansas'), score_source='espn', score_status='in_progress')
        pending = dict(self.game('Duke', 'Kansas'), gameid='two', date='2026-11-04',
                       score_source='espn', score_status='final')
        result = {r['team']: r for r in build_standings(
            self.directory, [self.game()], [final, live, pending, pending], self.aliases,
            '2026-27', '2026-11-07')}
        self.assertEqual(result['Iowa State']['wins'], 1)
        self.assertEqual(result['Kansas']['wins'], 0)
        self.assertEqual(result['Kansas']['losses'], 2)

    def test_state_and_saint_aliases_resolve_without_confusion(self):
        directory = [dict(team=n) for n in ['Iowa State', 'Cal State Fullerton', 'McNeese', "Saint Mary's", "Mount St. Mary's"]]
        aliases = [dict(source_name='McNeese State', canonical_name='McNeese'),
                   dict(source_name="St. Mary's", canonical_name="Saint Mary's")]
        resolve = team_resolver(directory, aliases)
        self.assertEqual(resolve('Iowa St.'), 'Iowa State')
        self.assertEqual(resolve('Cal St. Fullerton'), 'Cal State Fullerton')
        self.assertEqual(resolve('McNeese St.'), 'McNeese')
        self.assertEqual(resolve("St. Mary's"), "Saint Mary's")
        self.assertEqual(resolve("Mount St. Mary's"), "Mount St. Mary's")


class RankingsRouteTests(unittest.TestCase):
    def load_route(self, query, records):
        tree = ast.parse(Path('api.py').read_text())
        route = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'rankings')
        route.decorator_list = []
        ns = dict(request=request, date=date, _as_of_arg=lambda: date(2026, 11, 7),
                  arizona_today=lambda: date(2026, 11, 7), get_season=lambda _: '2026-27',
                  _query=query, jsonify=lambda x: x, _logo_sql=lambda _: 'NULL',
                  _conference_source_sql=lambda _: 'conferences c',
                  _attach_standings_records=records,
                  _canonicalize_rankings=lambda rows, source, **_: [dict(r, team='Iowa State', logo_url='logo') for r in rows])
        exec(compile(ast.Module(body=[route], type_ignores=[]), 'api.py', 'exec'), ns)
        return ns['rankings']

    def test_ap_uses_selected_season_and_own_records(self):
        calls = []
        def query(sql, params=(), one=False):
            calls.append((sql, params))
            if one:
                return dict(poll_id=1, poll_date='2026-11-01', season='2026-27')
            if 'SELECT a.rank' in sql:
                return [dict(team='Kansas', wins=0, losses=0)]
            return []
        def records(rows, season):
            self.assertEqual(season, '2026-27')
            return [dict(rows[0], wins=2, losses=1)]
        route = self.load_route(query, records)
        with Flask(__name__).test_request_context('/api/rankings?source=ap'):
            result = route()
        self.assertEqual(result['rows'][0]['wins'], 2)
        self.assertIn('season = %s', calls[0][0])
        self.assertEqual(calls[0][1], ('2026-27', date(2026, 11, 7)))

    def test_kenpom_route_applies_directory_mapping(self):
        route = self.load_route(lambda *args: [dict(team='Iowa St.', through_date='2026-11-07')], None)
        with Flask(__name__).test_request_context('/api/rankings?source=kenpom'):
            result = route()
        self.assertEqual(result['rows'][0]['team'], 'Iowa State')
        self.assertEqual(result['rows'][0]['logo_url'], 'logo')
