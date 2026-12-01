"""
backend/app/services/rate_limit.py

A small in-memory sliding-window limiter. No database, no framework; the clock
is injectable so the tests need no sleeping.

Limits of this design (stated on purpose):
- Counters live in one process. A restart clears them, and several workers
  would each keep their own counts. Switch to Redis (already in the stack)
  when the app runs more than one worker.
- It cannot tell users apart behind a shared proxy address; see api/limits.py.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import Callable, Deque, Dict


class RateLimiter:
    def __init__(
        self,
        max_events: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.max_events = max_events
        self.window = window_seconds
        self._clock = clock
        self._events: Dict[str, Deque[float]] = {}
        self._lock = threading.Lock()
        self._calls = 0

    # -- internals (call with the lock held) --
    def _prune(self, key: str, now: float) -> Deque[float]:
        events = self._events.get(key)
        if events is None:
            return deque()
        cutoff = now - self.window
        while events and events[0] <= cutoff:
            events.popleft()
        if not events:
            del self._events[key]
            return deque()
        return events

    def _wait(self, events: Deque[float], now: float) -> int:
        if len(events) < self.max_events:
            return 0
        return max(1, math.ceil(events[0] + self.window - now))

    def _sweep(self, now: float) -> None:
        # Drop keys whose events have all expired, so memory stays bounded.
        self._calls += 1
        if self._calls % 500:
            return
        for key in list(self._events):
            self._prune(key, now)

    # -- public --
    def retry_after(self, key: str) -> int:
        """Seconds until `key` may act again; 0 if it is not blocked. Records nothing."""
        with self._lock:
            now = self._clock()
            return self._wait(self._prune(key, now), now)

    def record(self, key: str) -> None:
        """Count one event for `key` (used for failed logins)."""
        with self._lock:
            now = self._clock()
            events = self._prune(key, now)
            events.append(now)
            self._events[key] = events
            self._sweep(now)

    def allow(self, key: str) -> int:
        """Count one event unless `key` is over the limit. Returns 0 if allowed,
        otherwise the seconds to wait (and the refused attempt is not counted)."""
        with self._lock:
            now = self._clock()
            events = self._prune(key, now)
            wait = self._wait(events, now)
            if wait:
                return wait
            events.append(now)
            self._events[key] = events
            self._sweep(now)
            return 0

    def reset(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def size(self) -> int:
        with self._lock:
            return len(self._events)
