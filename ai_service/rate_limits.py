"""Deployment-safe sliding-window rate limiting (process-local or shared MongoDB)."""
from __future__ import annotations

import logging
import os
from collections import deque
from datetime import datetime, timedelta, timezone
from threading import Lock
from time import monotonic
from typing import Any

logger = logging.getLogger("ai_ocean_intelligence.rate_limits")


class SlidingWindowLimiter:
    """Bounded, thread-safe process-local limiter; keys contain no raw email addresses."""

    backend = "memory"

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


class MongoRateLimiter:
    """Shared multi-worker fixed-window counter backed by MongoDB atomic upsert.

    Falls back cleanly to the local limiter if MongoDB is unreachable so rate limiting
    never silently disables itself or crashes unrelated requests.
    """

    backend = "mongodb"

    def __init__(self, collection_provider=None, fallback: SlidingWindowLimiter | None = None):
        self._collection_provider = collection_provider
        self._fallback = fallback or SlidingWindowLimiter()
        self._index_ready = False

    def _get_collection(self):
        if callable(self._collection_provider):
            return self._collection_provider()
        from identity_service import store

        if getattr(store, "backend", None) != "mongodb":
            return None
        col_fn = getattr(store, "_collection", None)
        if not callable(col_fn):
            return None
        return col_fn("rate_limit_buckets")

    def consume(self, key: str, limit: int, window_seconds: int) -> int | None:
        try:
            col = self._get_collection()
            if col is None:
                return self._fallback.consume(key, limit, window_seconds)
            if not self._index_ready:
                try:
                    col.create_index("expires_at", name="rate_limit_ttl", expireAfterSeconds=0)
                except Exception:
                    pass
                self._index_ready = True
            now_dt = datetime.now(timezone.utc)
            bucket = int(now_dt.timestamp()) // max(1, int(window_seconds))
            bucket_id = f"{key}:{bucket}"
            expires_at = datetime.fromtimestamp((bucket + 1) * max(1, int(window_seconds)), tz=timezone.utc)
            from pymongo import ReturnDocument

            doc: dict[str, Any] | None = col.find_one_and_update(
                {"_id": bucket_id},
                {
                    "$inc": {"count": 1},
                    "$setOnInsert": {"key": key, "expires_at": expires_at + timedelta(seconds=5)},
                },
                upsert=True,
                return_document=ReturnDocument.AFTER,
            )
            count = int((doc or {}).get("count", 1))
            if count > limit:
                remaining = (expires_at - now_dt).total_seconds()
                return max(1, int(remaining + 0.999))
            return None
        except Exception as exc:
            logger.warning("Shared MongoDB rate limiter unavailable (%s); using local fallback.", type(exc).__name__)
            return self._fallback.consume(key, limit, window_seconds)

    def clear(self) -> None:
        self._fallback.clear()


def _create_default_limiter() -> SlidingWindowLimiter | MongoRateLimiter:
    mode = os.environ.get("RATE_LIMIT_BACKEND", "auto").strip().lower()
    local = SlidingWindowLimiter()
    if mode == "memory":
        return local
    if mode == "mongodb":
        return MongoRateLimiter(fallback=local)
    # auto: use MongoDB when configured, local memory otherwise.
    if os.environ.get("MONGODB_URI", "").strip():
        return MongoRateLimiter(fallback=local)
    return local


def get_rate_limiter_status() -> dict[str, Any]:
    configured = os.environ.get("RATE_LIMIT_BACKEND", "auto").strip().lower()
    active_backend = getattr(identity_limiter, "backend", "memory")
    return {
        "configured_mode": configured,
        "active_backend": active_backend,
        "multi_worker_safe": active_backend == "mongodb",
        "note": (
            "Shared MongoDB rate-limit buckets enabled."
            if active_backend == "mongodb"
            else "Process-local sliding window active (single-worker safe). Set RATE_LIMIT_BACKEND=mongodb with MONGODB_URI for multi-worker deployments."
        ),
    }


identity_limiter: SlidingWindowLimiter | MongoRateLimiter = _create_default_limiter()
