"""Regression checks for fast joins without importing the API's startup datasets."""
import ast
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import Mock, patch

from flask import Flask
from utility.api_db import close_query_connection, query_connection


def sql_helpers():
    tree = ast.parse((Path(__file__).resolve().parents[1] / 'api.py').read_text())
    helpers = [node for node in tree.body if isinstance(node, ast.FunctionDef)
               and node.name in ('_conference_source_sql', '_conference_team_match_sql')]
    namespace = {}
    exec(compile(ast.Module(body=helpers, type_ignores=[]), 'api.py', 'exec'), namespace)
    return namespace


class ConferenceJoinTests(unittest.TestCase):
    def test_expanded_join_preserves_aliases_and_counts(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript('''
            CREATE TABLE conferences (season TEXT, team TEXT, conference TEXT);
            CREATE TABLE name_mappings (mapping_type TEXT, source TEXT, source_name TEXT, canonical_name TEXT);
            CREATE TABLE boxes (season TEXT, team TEXT, points INTEGER);
            INSERT INTO conferences VALUES ('2025-26', 'Alpha State', 'Old'),
                ('2026-27', 'Alpha State', 'New'), ('2025-26', 'Beta–College', 'Other');
            INSERT INTO name_mappings VALUES ('team', 'a', 'Alpha St.', 'Alpha State'),
                ('team', 'b', 'Alpha St.', 'Alpha State'),
                ('team', 'c', 'Alpha State', 'Reverse'),
                ('team', 'd', 'Two hops', 'Alpha St.'),
                ('player', 'a', 'Wrong', 'Alpha State');
            INSERT INTO boxes VALUES ('2025-26', 'Alpha St.', 10),
                ('2025-26', 'Alpha State', 20), ('2025-26', 'Reverse', 30),
                ('2025-26', 'Beta-College', 40), ('2026-27', 'Alpha St.', 50),
                ('2025-26', 'Two hops', 60), ('2025-26', 'Wrong', 70);
        ''')
        helpers = sql_helpers()
        columns = 'SELECT b.season, c.team, c.conference, SUM(b.points) FROM boxes b JOIN '
        old = columns + 'conferences c ON c.season=b.season AND ' + helpers['_conference_team_match_sql']('c', 'b.team')
        new = columns + helpers['_conference_source_sql']() + " ON c.season=b.season AND c.source_team=REPLACE(b.team, '–', '-')"
        suffix = ' GROUP BY b.season, c.team, c.conference ORDER BY b.season, c.team'
        expected = [('2025-26', 'Alpha State', 'Old', 60),
                    ('2025-26', 'Beta–College', 'Other', 40),
                    ('2026-27', 'Alpha State', 'New', 50)]
        self.assertEqual(db.execute(old + suffix).fetchall(), expected)
        self.assertEqual(db.execute(new + suffix).fetchall(), expected)


class QueryConnectionTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.teardown_appcontext(close_query_connection)

    @patch('utility.api_db.get_db_connection')
    def test_reused_within_request_closed_between_requests(self, connect):
        first, second = Mock(), Mock()
        connect.side_effect = [first, second]
        with self.app.test_request_context('/'):
            with query_connection() as connection:
                self.assertIs(connection, first)
            with query_connection() as connection:
                self.assertIs(connection, first)
            first.close.assert_not_called()
        first.close.assert_called_once()
        with self.app.test_request_context('/'):
            with query_connection() as connection:
                self.assertIs(connection, second)
        second.close.assert_called_once()

    @patch('utility.api_db.get_db_connection')
    def test_closed_after_failure(self, connect):
        with self.assertRaises(ValueError):
            with self.app.test_request_context('/'):
                with query_connection():
                    raise ValueError('query failed')
        connect.return_value.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
