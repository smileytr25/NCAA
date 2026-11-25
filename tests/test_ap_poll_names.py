"""AP poll team names match ours: aliases apply to new polls and to stored history."""
from pathlib import Path
import tempfile
import unittest

from scraper.ap_poll_scraper import AP_TEAM_ALIASES, rename_stored_teams
from utility.sqlite_compat import Connection


class ApPollNameTests(unittest.TestCase):
    def test_bare_miami_is_miami_florida(self):
        self.assertEqual(AP_TEAM_ALIASES['Miami'], 'Miami (FL)')

    def test_stored_rows_are_renamed_once_without_duplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Connection(Path(directory) / 'db.sqlite')
            with db.cursor() as cursor:
                cursor.execute('CREATE TABLE ap_polls (poll_id INTEGER, team TEXT, rank INTEGER, PRIMARY KEY (poll_id, team))')
                cursor.executemany('INSERT INTO ap_polls VALUES (%s, %s, %s)',
                                   [(1, 'Miami', 14), (2, 'Miami', 17), (2, 'Miami (FL)', 17), (2, 'Miami (OH)', 25)])
                self.assertEqual(rename_stored_teams(cursor, AP_TEAM_ALIASES), 1)
                cursor.execute('SELECT poll_id, team FROM ap_polls ORDER BY poll_id, team')
                self.assertEqual([tuple(row) for row in cursor.fetchall()],
                                 [(1, 'Miami (FL)'), (2, 'Miami (FL)'), (2, 'Miami (OH)')])
                self.assertEqual(rename_stored_teams(cursor, AP_TEAM_ALIASES), 0)  # Idempotent.
            db.close()


if __name__ == '__main__':
    unittest.main()
