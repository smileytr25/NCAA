from concurrent.futures import ThreadPoolExecutor
from threading import Event
import unittest

from utility.march_lab_cache import SnapshotCache


class SnapshotCacheTests(unittest.TestCase):
    def test_concurrent_requests_share_one_build(self):
        cache = SnapshotCache()
        started, release = Event(), Event()
        builds = []
        def build():
            builds.append(1)
            started.set()
            self.assertTrue(release.wait(2))
            return b'snapshot'
        with ThreadPoolExecutor(max_workers=8) as workers:
            first = workers.submit(cache.get_or_build, 'date-revision', build)
            self.assertTrue(started.wait(2))
            others = [workers.submit(cache.get_or_build, 'date-revision', build) for _ in range(7)]
            release.set()
            self.assertEqual(first.result(), b'snapshot')
            self.assertTrue(all(future.result() == b'snapshot' for future in others))
        self.assertEqual(len(builds), 1)

    def test_expiry_revision_and_bounded_storage(self):
        now = [0]
        cache = SnapshotCache(ttl=120, max_entries=2, clock=lambda: now[0])
        self.assertEqual(cache.get_or_build(('date', 1), lambda: 'old'), 'old')
        self.assertEqual(cache.get_or_build(('date', 1), lambda: 'unexpected'), 'old')
        self.assertEqual(cache.get_or_build(('date', 2), lambda: 'new revision'), 'new revision')
        now[0] = 121
        self.assertEqual(cache.get_or_build(('date', 1), lambda: 'expired'), 'expired')
        cache.get_or_build('second', lambda: 2)
        cache.get_or_build('third', lambda: 3)
        self.assertLessEqual(len(cache._values), 2)
        self.assertEqual(cache.get_or_build(('date', 1), lambda: 'evicted'), 'evicted')

    def test_failed_build_can_be_retried(self):
        cache = SnapshotCache()
        def fail():
            raise ValueError('temporary database failure')
        with self.assertRaisesRegex(ValueError, 'temporary'):
            cache.get_or_build('key', fail)
        self.assertEqual(cache.get_or_build('key', lambda: 'recovered'), 'recovered')
