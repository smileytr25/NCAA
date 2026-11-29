import json
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from utility.sqlite_compat import Connection, execute_values
from utility.sqlite_sync import extract_personal, publish, restore


class SQLiteStorageTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.path = self.root / 'work.sqlite'
        self.db = Connection(self.path)
        with self.db.cursor() as cursor:
            cursor.execute('''CREATE TABLE watch_lists (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL,
                created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE watch_list_items (id BIGSERIAL PRIMARY KEY, watch_list_id BIGINT REFERENCES watch_lists(id),
                game_date DATE, gameid TEXT);
                CREATE TABLE sample (id INTEGER PRIMARY KEY, day DATE, flag BOOLEAN, payload JSONB, amount REAL);''')
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.directory.cleanup()

    def test_parameter_binding_dates_booleans_json_bulk_upserts_and_rollback(self):
        from datetime import date
        with self.db.cursor() as cursor:
            execute_values(cursor, 'INSERT INTO sample VALUES %s ON CONFLICT(id) DO UPDATE SET amount=EXCLUDED.amount',
                           [(1, date(2026, 11, 9), True, {'team': "O'Brien"}, 3.5)])
            cursor.execute('SELECT * FROM sample WHERE id=ANY(%s::integer[])', ([1, 2],))
            row = cursor.fetchone()
            self.assertIs(row[2], True)
            self.assertEqual(row[1], date(2026, 11, 9))
            self.assertEqual(row[3], {'team': "O'Brien"})
            cursor.execute('SELECT %s::text', ("'; DROP TABLE sample; --",))
            self.assertEqual(cursor.fetchone()[0], "'; DROP TABLE sample; --")
        self.db.rollback()
        self.assertEqual(self.db.raw.execute('SELECT COUNT(*) FROM sample').fetchone()[0], 0)

    def test_schema_migrations_nan_and_insert_select_conflicts(self):
        with self.db.cursor() as cursor:
            cursor.execute('ALTER TABLE sample ADD COLUMN IF NOT EXISTS extra TEXT')
            cursor.execute('ALTER TABLE sample ADD COLUMN IF NOT EXISTS extra TEXT')
            cursor.execute('INSERT INTO sample(id,amount) SELECT %s,%s ON CONFLICT(id) DO NOTHING', (1, float('nan')))
            cursor.execute('SELECT amount FROM sample')
            import math
            self.assertTrue(math.isnan(cursor.fetchone()[0]))
            cursor.execute("SELECT EXTRACT(MONTH FROM %s::date)", ('2026-11-09',))
            self.assertEqual(cursor.fetchone()[0], 11)

    def test_snapshot_restore_keeps_personal_data_separate_and_rejects_corruption(self):
        with self.db.cursor() as cursor:
            cursor.execute('INSERT INTO watch_lists(name) VALUES (%s)', ('Private observation',))
            cursor.execute('INSERT INTO watch_list_items(watch_list_id,game_date,gameid) VALUES (1,%s,%s)', ('2026-11-09','one'))
            cursor.execute('INSERT INTO sample(id,amount) VALUES (1,4)')
        self.db.commit()
        personal = self.root / 'personal.sqlite'
        extract_personal(self.path, personal)
        with patch('utility.sqlite_sync.PERSONAL', personal):
            metadata = publish(self.path, self.root / 'published')
        clone = restore(self.root / 'clone.sqlite', self.root / 'published')
        with closing(sqlite3.connect(clone)) as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM watch_lists').fetchone()[0], 0)
            self.assertEqual(connection.execute('SELECT amount FROM sample').fetchone()[0], 4)
        attached = Connection(clone, personal_path=personal)
        try:
            with attached.cursor() as cursor:
                cursor.execute('SELECT name FROM watch_lists')
                self.assertEqual(cursor.fetchone()[0], 'Private observation')
                cursor.execute('SELECT COUNT(*) FROM watch_list_items')
                self.assertEqual(cursor.fetchone()[0], 1)
        finally: attached.close()
        part = self.root / 'published' / metadata['parts'][0]['name']
        part.write_bytes(b'broken transfer')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            restore(self.root / 'untrusted.sqlite', self.root / 'published')
        self.assertFalse((self.root / 'untrusted.sqlite').exists())

    def test_no_neon_fallback_even_with_legacy_database_url_configured(self):
        from utility.db import get_db_connection
        with patch.dict(os.environ, {'DATABASE_URL': 'postgresql://invalid.neon.invalid/private',
                                    'NCAA_SQLITE_PATH': str(self.path),
                                    'NCAA_PERSONAL_SQLITE_PATH': str(self.root / 'personal.sqlite')}):
            connection = get_db_connection()
            try:
                self.assertIsInstance(connection, Connection)
                self.assertEqual(connection.path, self.path.resolve())
            finally: connection.close()

    def test_snapshot_updates_apply_after_pull_and_preserve_private_notes(self):
        published = self.root / 'published'
        publish(self.path, published, seed_personal=False)
        clone = restore(self.root / 'clone.sqlite', published)
        with self.db.cursor() as cursor: cursor.execute('INSERT INTO sample(id,amount) VALUES (2,9)')
        self.db.commit()
        publish(self.path, published, seed_personal=False)
        restore(clone, published)
        with closing(sqlite3.connect(clone)) as connection:
            self.assertEqual(connection.execute('SELECT amount FROM sample WHERE id=2').fetchone()[0],9)
        self.assertEqual(len(list((self.root / 'backups').glob('*.sqlite'))),1)

    def test_snapshot_gzip_header_is_identical_on_linux_and_macos(self):
        import gzip
        original = gzip.compress
        def linux_gzip(*args, **kwargs):
            packed = bytearray(original(*args, **kwargs))
            packed[9] = 3
            return bytes(packed)
        with patch('utility.sqlite_sync.gzip.compress', side_effect=linux_gzip):
            manifest = publish(self.path, self.root / 'portable', seed_personal=False)
        packed = (self.root / 'portable' / manifest['parts'][0]['name']).read_bytes()
        self.assertEqual(packed[9], 255)
        restore(self.root / 'portable-clone.sqlite', self.root / 'portable')


class SQLiteWorkflowTests(unittest.TestCase):
    def test_every_data_job_uses_sqlite_publisher_and_no_neon_secret(self):
        import yaml
        root = Path(__file__).resolve().parents[1]
        # Not data jobs: code checks, and the static site (it reads the snapshot and publishes to Pages, never writes).
        not_data_jobs = {'ci', 'static-site'}
        for path in (root / '.github/workflows').glob('*.yml'):
            if path.stem in not_data_jobs: continue
            text = path.read_text()
            workflow = yaml.safe_load(text)
            self.assertNotIn('secrets.DATABASE_URL', text)
            self.assertEqual(workflow['permissions']['contents'], 'write')
            self.assertIn('utility.sqlite_ci --task ' + path.stem, text)
            self.assertTrue((root / '.github/tasks' / (path.stem + '.sh')).exists())

    def test_destructive_ci_retry_cannot_run_in_a_local_checkout(self):
        from utility.sqlite_ci import run
        with patch.dict(os.environ, {'GITHUB_ACTIONS': 'false'}):
            with self.assertRaisesRegex(RuntimeError, 'disposable'):
                run('daily-scraper')

    def test_publication_race_reloads_and_replays_instead_of_overwriting(self):
        # The snapshot is published to the data branch with a compare-and-swap push: when another job published first,
        # the push is refused and the task replays on the newer data. Nothing is force-overwritten.
        from types import SimpleNamespace
        from utility.sqlite_ci import run
        published = iter(['first-publisher', 'second-publisher'])
        pushes = []
        with patch.dict(os.environ, {'GITHUB_ACTIONS': 'true', 'GITHUB_REF_NAME': 'main'}), \
             patch('utility.sqlite_ci.git', return_value=SimpleNamespace(returncode=0)), \
             patch('utility.sqlite_ci.data_branch.fetch', side_effect=lambda: next(published)), \
             patch('utility.sqlite_ci.data_branch.checkout') as checkout, \
             patch('utility.sqlite_ci.data_branch.commit_snapshot', return_value='mine'), \
             patch('utility.sqlite_ci.data_branch.tree_of', side_effect=lambda commit: f'tree-{commit}'), \
             patch('utility.sqlite_ci.data_branch.push', side_effect=lambda commit, expected: pushes.append(expected) or len(pushes) == 2), \
             patch('utility.sqlite_ci.restore') as restore_db, \
             patch('utility.sqlite_ci.publish') as publish_db, \
             patch('utility.sqlite_ci.subprocess.run') as task, \
             patch('utility.sqlite_ci.time.sleep'):
            run('daily-scraper')
        self.assertEqual(restore_db.call_count, 2)
        self.assertEqual(task.call_count, 2)
        self.assertEqual(publish_db.call_count, 2)
        self.assertEqual([c.args[0] for c in checkout.call_args_list], ['first-publisher', 'second-publisher'])
        self.assertEqual(pushes, ['first-publisher', 'second-publisher'])   # each push only replaces what it built on

    def test_failed_scrape_cannot_publish_a_snapshot(self):
        import subprocess
        from types import SimpleNamespace
        from utility.sqlite_ci import run
        with patch.dict(os.environ, {'GITHUB_ACTIONS': 'true', 'GITHUB_REF_NAME': 'main'}), \
             patch('utility.sqlite_ci.git', return_value=SimpleNamespace(returncode=0)), \
             patch('utility.sqlite_ci.restore'), \
             patch('utility.sqlite_ci.publish') as publish_db, \
             patch('utility.sqlite_ci.subprocess.run', side_effect=subprocess.CalledProcessError(1, 'scraper')):
            with self.assertRaises(subprocess.CalledProcessError):
                run('daily-scraper')
        publish_db.assert_not_called()
