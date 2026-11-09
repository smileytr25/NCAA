"""Bounded, short-lived snapshots with one build per concurrent request key."""
from collections import OrderedDict
from concurrent.futures import Future
from threading import Lock
from time import monotonic


class SnapshotCache:
    def __init__(self, ttl=120, max_entries=4, clock=monotonic):
        self.ttl = ttl
        self.max_entries = max_entries
        self.clock = clock
        self._lock = Lock()
        self._values = OrderedDict()
        self._pending = {}

    def get_or_build(self, key, build):
        with self._lock:
            expired = [item for item, (expires, _) in self._values.items() if expires <= self.clock()]
            for item in expired:
                del self._values[item]
            if key in self._values:
                self._values.move_to_end(key)
                return self._values[key][1]
            future = self._pending.get(key)
            owner = future is None
            if owner:
                future = Future()
                self._pending[key] = future
        if not owner:
            return future.result()
        try:
            value = build()
        except BaseException as error:
            with self._lock:
                self._pending.pop(key, None)
                future.set_exception(error)
            raise
        with self._lock:
            self._values[key] = (self.clock() + self.ttl, value)
            while len(self._values) > self.max_entries:
                self._values.popitem(last=False)
            self._pending.pop(key, None)
            future.set_result(value)
        return value
