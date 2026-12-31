"""Small process-local sliding-window limits for sensitive identity endpoints."""
from __future__ import annotations

from collections import deque
from threading import Lock
from time import monotonic


class SlidingWindowLimiter:
    """Bounded, thread-safe process-local limiter; keys contain no raw email addresses."""

    def __init__(self, max_keys: int = 20_000):
        self._events: dict[str, deque[float]] = {}
        self._lock = Lock()
        self._max_keys = max_keys

    def consume(self, key: str, limit: int, window_seconds: int) -> int | None:
        now = monotonic()
        cutoff = now - window_seconds
        with self._lock:
            events = self._events.setdefault(key, deque())
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                return max(1, int(events[0] + window_seconds - now + 0.999))
            events.append(now)
            if len(self._events) > self._max_keys:
                stale = [name for name, values in self._events.items() if not values or values[-1] <= cutoff]
                for name in stale:
                    self._events.pop(name, None)
            return None

    def clear(self) -> None:
        with self._lock:
            self._events.clear()


identity_limiter = SlidingWindowLimiter()
