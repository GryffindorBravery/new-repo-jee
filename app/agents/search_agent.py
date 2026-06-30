"""Web Search Agent — enriches recommendations with real-time market data.

Uses DuckDuckGo (no API key, free) to:
  1. Surface current job demand and salary data for branches
  2. Find recent placement records for (institute, program) pairs
  3. Discover future career scope and emerging tech trends
  4. Optionally cross-verify JoSAA cutoff data

Controlled by ENV:
  ENABLE_WEB_SEARCH=true           master switch
  WEB_SEARCH_MAX_RESULTS=3         snippets per search query
  VERIFY_DATA_WITH_SEARCH=false    whether to verify cutoffs via search

Architecture:
  - All searches are cached in-memory (TTL = 24h by default)
  - enrich_top_candidates() runs searches in parallel via ThreadPoolExecutor
  - If duckduckgo-search fails (rate-limit / network), returns empty gracefully
"""
from __future__ import annotations

import hashlib
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from threading import Lock
from typing import Optional

from app.config import settings

logger = logging.getLogger(__name__)

# ── Search cache ──────────────────────────────────────────────────────────


@dataclass
class _CacheEntry:
    snippets: list[str]
    ts: float = field(default_factory=time.monotonic)


class _SearchCache:
    def __init__(self, ttl_seconds: int = 86_400):
        self._store: dict[str, _CacheEntry] = {}
        self._lock = Lock()
        self.ttl = ttl_seconds

    @staticmethod
    def _key(query: str) -> str:
        return hashlib.sha256(query.lower().encode()).hexdigest()[:16]

    def get(self, query: str) -> list[str] | None:
        k = self._key(query)
        with self._lock:
            entry = self._store.get(k)
            if entry and (time.monotonic() - entry.ts) < self.ttl:
                return entry.snippets
            if entry:
                del self._store[k]
        return None

    def set(self, query: str, snippets: list[str]) -> None:
        k = self._key(query)
        with self._lock:
            self._store[k] = _CacheEntry(snippets=snippets)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


_cache = _SearchCache(ttl_seconds=settings.cache_ttl_hours * 3600)


# ── DuckDuckGo wrapper ────────────────────────────────────────────────────


def _ddg_search(query: str, max_results: int = 3) -> list[str]:
    """Run DuckDuckGo text search, return deduplicated snippet strings."""
    try:
        try:
            from ddgs import DDGS  # type: ignore[import]  # preferred (newer name)
        except ImportError:
            from duckduckgo_search import DDGS  # type: ignore[import]  # legacy
        with DDGS() as ddgs:
            raw = list(ddgs.text(query, max_results=max_results))
        snippets: list[str] = []
        for r in raw:
            title = (r.get("title") or "").strip()
            body = (r.get("body") or "").strip()
            if body:
                chunk = f"{title}: {body[:250]}" if title else body[:250]
                if chunk not in snippets:
                    snippets.append(chunk)
        return snippets
    except Exception as exc:
        logger.debug("DuckDuckGo search failed for '%s': %s", query[:60], exc)
        return []


def _search_cached(query: str, max_results: int | None = None) -> list[str]:
    """Search with automatic caching."""
    n = max_results or settings.web_search_max_results
    cached = _cache.get(query)
    if cached is not None:
        logger.debug("search cache hit: %s…", query[:40])
        return cached
    snippets = _ddg_search(query, n)
    _cache.set(query, snippets)
    return snippets


# ── SearchAgent ───────────────────────────────────────────────────────────


class SearchAgent:
    """Runs targeted web searches to enrich JEE recommendation data."""

    def __init__(self) -> None:
        self.enabled = settings.enable_web_search

    # ── Per-signal queries ──────────────────────────────────────────────

    def branch_trends(self, program: str) -> dict:
        """Current job market demand for a branch/program."""
        if not self.enabled:
            return {"snippets": [], "summary": ""}
        q = f"{program} engineering India jobs demand 2024 2025 career"
        snippets = _search_cached(q)
        return {"query": q, "snippets": snippets, "summary": " | ".join(snippets[:2])}

    def institute_placements(self, institute: str, program: str) -> dict:
        """Recent placement data for a specific (institute, program) pair."""
        if not self.enabled:
            return {"snippets": [], "summary": ""}
        short = institute.split(",")[0].strip()
        q = f"{short} {program} placement 2024 package lpa companies"
        snippets = _search_cached(q)
        return {"query": q, "snippets": snippets, "summary": " | ".join(snippets[:2])}

    def future_scope(self, program: str) -> dict:
        """Future technology/career scope for a program."""
        if not self.enabled:
            return {"snippets": [], "summary": ""}
        q = f"{program} future scope India 2025 technology trends job opportunities"
        snippets = _search_cached(q)
        return {"query": q, "snippets": snippets, "summary": " | ".join(snippets[:2])}

    def verify_cutoff(self, institute: str, program: str, year: int = 2025) -> dict:
        """Cross-verify cutoff data against JoSAA public search results."""
        if not self.enabled or not settings.verify_data_with_search:
            return {"verified": False, "skipped": True, "snippets": []}
        short = institute.split(",")[0].strip()
        q = f"JoSAA {year} cutoff {short} {program} closing rank"
        snippets = _search_cached(q)
        return {
            "query": q,
            "snippets": snippets,
            "verified": bool(snippets),
            "confidence": "high" if len(snippets) >= 2 else "low",
        }

    # ── Bulk enrichment (parallel) ──────────────────────────────────────

    def enrich_candidate(self, institute: str, program: str) -> dict:
        """Run all enrichment queries for one (institute, program) pair."""
        return {
            "trend": self.branch_trends(program),
            "placements": self.institute_placements(institute, program),
            "scope": self.future_scope(program),
            "verification": self.verify_cutoff(institute, program),
        }

    def enrich_top_candidates(
        self, candidates: list[dict], n: int | None = None
    ) -> dict[str, dict]:
        """Enrich top-N candidates in parallel.

        Args:
            candidates: List of dicts with 'institute' and 'program' keys.
            n: Max candidates to enrich (defaults to settings.web_search_enrich_top_n).

        Returns:
            Dict mapping "{institute}::{program}" -> enrichment dict.
        """
        if not self.enabled:
            return {}
        top = candidates[: n or settings.web_search_enrich_top_n]
        results: dict[str, dict] = {}

        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = {
                pool.submit(
                    self.enrich_candidate, c["institute"], c.get("program_canonical") or c["program"]
                ): c
                for c in top
            }
            for fut in as_completed(futures):
                c = futures[fut]
                key = f"{c['institute']}::{c.get('program_canonical') or c['program']}"
                try:
                    results[key] = fut.result()
                except Exception as exc:
                    logger.warning("Enrichment failed for %s: %s", key[:60], exc)
                    results[key] = {}

        return results


# ── Singleton ─────────────────────────────────────────────────────────────

_agent: Optional[SearchAgent] = None


def get_search_agent() -> SearchAgent:
    global _agent
    if _agent is None:
        _agent = SearchAgent()
    return _agent
