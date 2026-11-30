"""Barttorvik T-Rank files: layout checks, parsing, point-in-time reads, projections and the importer's refusals."""
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from scraper import torvik_scraper
from utility.external_http import SourceError
from utility.external_teams import TeamIndex
from utility.sqlite_compat import Connection
from utility.torvik import (TORVIK_SCHEMA_SQL, LayoutError, check_team_header, latest_ratings, national_averages,
                            parse_player_rows, parse_team_rows, predicted_margin, season_label, torvik_year,
                            validate_player_rows)

HEADER = ['rank', 'team', 'conf', 'record', 'adjoe', 'oe Rank', 'adjde', 'de Rank', 'barthag', 'rank', 'proj. W', 'Proj. L',
          'Pro Con W', 'Pro Con L', 'Con Rec.', 'sos', 'ncsos', 'consos', 'Proj. SOS', 'Proj. Noncon SOS', 'Proj. Con SOS',
          'elite SOS', 'elite noncon SOS', 'Opp OE', 'Opp DE', 'Opp Proj. OE', 'Opp Proj DE', 'Con Adj OE', 'Con Adj DE',
          'Qual O', 'Qual D', 'Qual Barthag', 'Qual Games', 'FUN', 'ConPF', 'ConPA', 'ConPoss', 'ConOE', 'ConDE',
          'ConSOSRemain', 'Conf Win%', 'WAB', 'WAB Rk', 'Fun Rk', 'adjt']


def team_row(rank, name, oe=110.0, de=100.0, tempo=68.0, barthag=0.7):
    row = [0] * 45
    row[:10] = [rank, name, 'B10', '5-1', oe, rank, de, rank, barthag, rank]
    row[14], row[41], row[42], row[44] = '1-0', 1.5, rank, tempo
    return row


def player_row(pid, name='Player', team='Purdue', year=2026, broken=False):
    row = [''] * 78
    row[:4] = [name, team, 'B10', 39]
    row[13], row[14], row[15] = 99, 120, 0.825
    row[16], row[17], row[18] = 133, 271, 0.491
    row[19], row[20], row[21] = 64, 177, (0.3 if broken else 0.362)
    row[24] = 26.8  # 120 FTA / 448 FGA
    row[25], row[26], row[31], row[32] = 'Sr', '6-0', year, str(pid)
    row[50], row[54], row[63], row[64] = 8.5, 34.5, 14.3, 'Pure PG'
    return row


class TeamFileTests(unittest.TestCase):
    def test_header_must_match(self):
        check_team_header(HEADER)
        with self.assertRaises(LayoutError):
            check_team_header(HEADER[:44] + ['tempo'])
        with self.assertRaises(LayoutError):
            check_team_header(['team', 'rank'] + HEADER[2:])

    def test_parses_and_refuses_implausible_files(self):
        rows = parse_team_rows([team_row(i + 1, f'T{i}') for i in range(330)])
        self.assertEqual((rows[0]['trank'], rows[0]['source_team'], rows[0]['adj_oe'], rows[0]['adj_tempo'], rows[0]['wab']),
                         (1, 'T0', 110.0, 68.0, 1.5))
        with self.assertRaises(LayoutError):  # Too few teams: a partial or error page.
            parse_team_rows([team_row(1, 'A')] * 10)
        with self.assertRaises(LayoutError):  # Columns shifted: tempo lands where efficiency belongs.
            parse_team_rows([team_row(i, f'T{i}', oe=68, tempo=110) for i in range(330)])
        with self.assertRaises(LayoutError):
            parse_team_rows([team_row(1, 'A')[:44]] * 330)

    def test_seasons(self):
        self.assertEqual(season_label(2027), '2026-27')
        self.assertEqual(torvik_year('2026-27'), 2027)


class PlayerFileTests(unittest.TestCase):
    def test_identity_checks_pin_the_column_order(self):
        rows = [player_row(i) for i in range(1200)]
        validate_player_rows(rows, 2026)
        parsed = parse_player_rows(rows, 2026)
        first = parsed[0]
        self.assertEqual((first['games'], first['ft_pct'], first['three_attempts'], first['bpm'], first['ppg'], first['class_year']),
                         (39, 0.825, 177, 8.5, 14.3, 'Sr'))
        with self.assertRaises(LayoutError):  # The wrong season's file.
            validate_player_rows(rows, 2027)
        with self.assertRaises(LayoutError):  # Percentages that no longer match makes/attempts: columns moved.
            validate_player_rows([player_row(i, broken=True) for i in range(1200)], 2026)
        with self.assertRaises(LayoutError):
            validate_player_rows(rows[:50], 2026)


class PointInTimeTests(unittest.TestCase):
    def test_only_snapshots_strictly_before_the_game_are_used(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Connection(Path(directory) / 'db.sqlite')
            with db.cursor() as cursor:
                cursor.execute(TORVIK_SCHEMA_SQL)
                for day, rank in (('2026-11-20', 9), ('2026-11-21', 3)):
                    cursor.execute('''INSERT INTO torvik_ratings (season, ranking_date, team, source_team, trank, adj_oe,
                        adj_de, adj_tempo, barthag) VALUES ('2026-27', %s, 'Duke', 'Duke', %s, 120, 95, 70, .9)''', (day, rank))
            db.commit()
            self.assertEqual(latest_ratings(db, '2026-11-21')['Duke']['trank'], 9)  # The 21st's own games aren't known yet.
            self.assertEqual(latest_ratings(db, '2026-11-22')['Duke']['trank'], 3)
            self.assertEqual(latest_ratings(db, '2026-11-20'), {})
            db.close()


class ProjectionTests(unittest.TestCase):
    def test_margin_total_and_home_court(self):
        good = dict(adj_oe=120.0, adj_de=95.0, adj_tempo=70.0)
        average = dict(adj_oe=105.0, adj_de=105.0, adj_tempo=68.0)
        averages = national_averages({'a': good, 'b': average})
        self.assertAlmostEqual(averages[0], 106.25)
        margin, total, possessions = predicted_margin(good, average, (105.0, 68.0), neutral=True)
        self.assertAlmostEqual(possessions, 70.0)
        self.assertAlmostEqual(margin, 70 * (120 * 105 / 105 - 105 * 95 / 105) / 100)
        home, _, _ = predicted_margin(good, average, (105.0, 68.0))
        self.assertAlmostEqual(home - margin, 3.0)
        flipped, _, _ = predicted_margin(average, good, (105.0, 68.0), neutral=True)
        self.assertAlmostEqual(flipped, -margin)
        self.assertIsNone(national_averages({}))


class ImporterTests(unittest.TestCase):
    def test_too_many_unknown_teams_refuse_the_file(self):
        index = TeamIndex(['A', 'B'])
        rows = [dict(source_team=name) for name in ('A', 'B', 'X1', 'X2', 'X3', 'X4')]
        with self.assertRaises(LayoutError):
            torvik_scraper.resolve_rows(rows, index, 'teams test')
        matched, unknown = torvik_scraper.resolve_rows(rows[:4], index, 'teams test')
        self.assertEqual(([r['team'] for r in matched], unknown), (['A', 'B'], ['X1', 'X2']))

    def test_two_source_teams_on_one_of_ours_refuse_the_file(self):
        index = TeamIndex(['UConn'])
        with self.assertRaises(LayoutError):
            torvik_scraper.resolve_rows([dict(source_team='UConn'), dict(source_team='Connecticut')], index, 'teams x')

    def test_a_missing_snapshot_is_none_and_errors_raise(self):
        with mock.patch.object(torvik_scraper, 'get', side_effect=SourceError('404 from barttorvik.com/x: nope')):
            self.assertIsNone(torvik_scraper.fetch_snapshot(None, __import__('datetime').date(2026, 4, 7)))
        with mock.patch.object(torvik_scraper, 'get', side_effect=SourceError('500 from barttorvik.com/x')):
            with self.assertRaises(SourceError):
                torvik_scraper.fetch_snapshot(None, __import__('datetime').date(2026, 4, 7))
        page = mock.Mock(content=b'<html>maintenance</html>')
        with mock.patch.object(torvik_scraper, 'get', return_value=page):
            with self.assertRaises(SourceError):
                torvik_scraper.fetch_snapshot(None, __import__('datetime').date(2026, 4, 7))


if __name__ == '__main__':
    unittest.main()
