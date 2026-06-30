"""In-process LRU cache for LLM responses.

Caches by (profile_hash, top_recommendations_hash) so the same session+results
never generates a second LLM call. TTL-based eviction + size cap.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from typing import Any


class LLMCache:
    """Thread-safe TTL + size-capped LRU cache."""

    def __init__(self, max_size: int = 500, ttl_seconds: int = 86400):
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._store: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def make_key(profile: dict, recs: list[dict]) -> str:
        """Create a stable cache key from profile + recommendations."""
        profile_str = json.dumps(profile, sort_keys=True, default=str)
        recs_str = json.dumps(
            sorted(
                [(r.get("institute", ""), r.get("program_canonical", ""), r.get("composite_score", 0))
                 for r in recs],
                key=lambda x: x[2] if len(x) > 2 else 0,
            ),
        )
        h = hashlib.sha256()
        h.update(profile_str.encode())
        h.update(b"|")
        h.update(recs_str.encode())
        return h.hexdigest()[:32]

    def get(self, key: str) -> Any | None:
        with self._lock:
            if key not in self._store:
                return None
            ts, value = self._store[key]
            if time.time() - ts > self.ttl_seconds:
                del self._store[key]
                return None
            # Move to end (LRU refresh)
            self._store.move_to_end(key)
            return value

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            if key in self._store:
                self._store.move_to_end(key)
            self._store[key] = (time.time(), value)
            # Evict oldest if over capacity
            while len(self._store) > self.max_size:
                self._store.popitem(last=False)

    def stats(self) -> dict:
        with self._lock:
            now = time.time()
            valid = sum(1 for ts, _ in self._store.values() if now - ts <= self.ttl_seconds)
            return {
                "size": len(self._store),
                "valid_entries": valid,
                "max_size": self.max_size,
                "ttl_seconds": self.ttl_seconds,
            }


_cache: LLMCache | None = None


def get_cache() -> LLMCache:
    """Return the global LLM cache instance (lazy init)."""
    global _cache
    if _cache is None:
        _cache = LLMCache()
    return _cache
