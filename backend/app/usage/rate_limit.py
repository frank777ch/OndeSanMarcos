"""Límite de peticiones por cliente para `POST /api/usage`, en memoria (RF-41.7).

La clave es la IP del cliente, que solo vive aquí y nunca se guarda en la base (RF-41.8).
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable


class SlidingWindowLimiter:
    def __init__(
        self,
        max_requests: int = 60,
        window: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
        max_keys: int = 10_000,
    ) -> None:
        self._max = max_requests
        self._window = window
        self._clock = clock
        self._max_keys = max_keys
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        with self._lock:
            now = self._clock()
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= self._window:
                hits.popleft()
            if len(hits) >= self._max:
                return False
            hits.append(now)
            if len(self._hits) > self._max_keys:
                self._trim(now)
            return True

    def _trim(self, now: float) -> None:
        self._hits = {k: v for k, v in self._hits.items() if v and now - v[-1] < self._window}
        while len(self._hits) > self._max_keys:
            self._hits.pop(next(iter(self._hits)))


usage_limiter = SlidingWindowLimiter()


def get_usage_limiter() -> SlidingWindowLimiter:
    return usage_limiter
