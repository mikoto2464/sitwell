"""Tiny in-memory sliding-window rate limiter.

Limits are per server process (not shared between workers or replicas) and are
reset on restart. That is enough to slow down password guessing and link-code
brute force for a small self-hosted deployment; put a real limiter in the
reverse proxy for anything bigger.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable

from .errors import ApiError

_MAX_KEYS = 50_000


class RateLimiter:
    def __init__(self, window_seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        self.window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int) -> None:
        """Record an attempt for ``key``; raise 429 when more than ``limit`` happened in the window."""
        now = self._clock()
        cutoff = now - self.window
        with self._lock:
            if len(self._hits) > _MAX_KEYS:
                self._prune(cutoff)
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= limit:
                retry = max(1, int(hits[0] - cutoff) + 1)
                raise ApiError(429, "rate_limited", "too many attempts, try again later", {"Retry-After": str(retry)})
            hits.append(now)

    def _prune(self, cutoff: float) -> None:
        for key in [k for k, v in self._hits.items() if not v or v[-1] <= cutoff]:
            del self._hits[key]
