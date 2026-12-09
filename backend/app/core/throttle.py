from __future__ import annotations

import threading
import time
from collections import defaultdict


class LoginThrottle:
    """In-memory login failure throttle. Production should use Redis."""

    def __init__(self, max_failures: int = 5, window_seconds: int = 300, lock_seconds: int = 300) -> None:
        self.max_failures = max_failures
        self.window = window_seconds
        self.lock_seconds = lock_seconds
        self._failures: dict[str, list[float]] = defaultdict(list)
        self._locked_until: dict[str, float] = {}
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> None:
        self._failures[key] = [t for t in self._failures[key] if now - t < self.window]

    def check(self, key: str) -> int:
        now = time.time()
        with self._lock:
            until = self._locked_until.get(key)
            if until and until > now:
                return int(until - now) + 1
            self._prune(key, now)
            return 0

    def record_failure(self, key: str) -> None:
        now = time.time()
        with self._lock:
            self._prune(key, now)
            self._failures[key].append(now)
            if len(self._failures[key]) >= self.max_failures:
                self._locked_until[key] = now + self.lock_seconds
                self._failures[key].clear()

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
            self._locked_until.pop(key, None)


login_throttle = LoginThrottle()
