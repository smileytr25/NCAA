from collections import deque
from time import monotonic, sleep
from typing import Callable

class RateLimiter:
    def __init__(self, max_requests: int = 15, window_seconds: float = 60.0, clock: Callable[[], float] = monotonic, sleeper: Callable[[float], None] = sleep) -> None:
        if max_requests < 1:
            raise ValueError("max_requests must be at least 1")
        
        if window_seconds <= 0:
            raise ValueError("window_seconds must be greater than 0")

        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock
        self._sleep = sleeper
        self.requests: deque[float] = deque()

    def _remove_expired(self, now: float) -> None:
        cutoff = now - self.window_seconds
        while self.requests and self.requests[0] <= cutoff:
            self.requests.popleft()

    def acquire(self) -> None:
        while True:
            now = self._clock()
            self._remove_expired(now)

            if len(self.requests) < self.max_requests:
                self.requests.append(now)
                return

            wait_seconds = self.requests[0] + self.window_seconds - now
            print(f"Rate limiter waiting {wait_seconds:.2f} seconds before next request.")
            self._sleep(max(wait_seconds, 0))

    @property
    def active_requests(self) -> int:
        """Return the number of requests currently in the rolling window."""
        now = self._clock()
        self._remove_expired(now)
        return len(self.requests)
