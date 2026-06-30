"""Rate-limit aware token/request counter for Groq free tier.

Tracks RPM, TPM, RPD against configurable limits. Returns whether a call
should be allowed; if not, the caller should fall back to templates.

Free-tier defaults (from groq.com/pricing):
  - 30 RPM
  - 6,000 TPM
  - 14,400 RPD
"""
from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass

from app.config import settings


@dataclass
class RateLimitStatus:
    allowed: bool
    reason: str = ""
    rpm_used: int = 0
    tpm_used: int = 0
    rpd_used: int = 0


class RateLimiter:
    """Thread-safe sliding-window rate limiter."""

    def __init__(
        self,
        rpm_limit: int | None = None,
        tpm_limit: int | None = None,
        rpd_limit: int | None = None,
    ):
        self.rpm_limit = rpm_limit or settings.groq_rpm_limit
        self.tpm_limit = tpm_limit or settings.groq_tpm_limit
        self.rpd_limit = rpd_limit or settings.groq_rpd_limit

        # Deques of timestamps (seconds) for sliding windows
        self._request_times: deque[float] = deque()
        self._token_times: deque[tuple[float, int]] = deque()  # (timestamp, tokens)
        self._day_start = time.time()
        self._daily_count = 0
        self._lock = threading.Lock()

    def _prune(self, now: float) -> None:
        """Remove expired entries from sliding windows."""
        # Prune request timestamps older than 60s
        while self._request_times and now - self._request_times[0] > 60:
            self._request_times.popleft()
        # Prune token timestamps older than 60s
        while self._token_times and now - self._token_times[0][0] > 60:
            self._token_times.popleft()
        # Reset daily counter if new day (UTC)
        if now - self._day_start > 86400:
            self._day_start = now
            self._daily_count = 0

    def check(self, estimated_tokens: int = 1500) -> RateLimitStatus:
        """Check if a request can be made right now.

        Args:
            estimated_tokens: Estimated token count for the upcoming request.
                Used to check TPM. Conservative default.

        Returns:
            RateLimitStatus with allowed flag and reason if not allowed.
        """
        with self._lock:
            now = time.time()
            self._prune(now)
            rpm_used = len(self._request_times)
            tpm_used = sum(t for _, t in self._token_times)
            rpd_used = self._daily_count

            if rpd_used >= self.rpd_limit:
                return RateLimitStatus(False, "Daily limit reached", rpm_used, tpm_used, rpd_used)
            if rpm_used >= self.rpm_limit:
                return RateLimitStatus(False, "Per-minute request limit reached", rpm_used, tpm_used, rpd_used)
            if tpm_used + estimated_tokens > self.tpm_limit:
                return RateLimitStatus(False, "Per-minute token limit would be exceeded", rpm_used, tpm_used, rpd_used)

            return RateLimitStatus(True, "", rpm_used, tpm_used, rpd_used)

    def record(self, tokens_used: int) -> None:
        """Record that a request was made (call after a successful API call)."""
        with self._lock:
            now = time.time()
            self._request_times.append(now)
            self._token_times.append((now, tokens_used))
            self._daily_count += 1

    def get_stats(self) -> dict:
        """Return current rate-limit usage for monitoring."""
        with self._lock:
            now = time.time()
            self._prune(now)
            return {
                "rpm_used": len(self._request_times),
                "rpm_limit": self.rpm_limit,
                "tpm_used": sum(t for _, t in self._token_times),
                "tpm_limit": self.tpm_limit,
                "rpd_used": self._daily_count,
                "rpd_limit": self.rpd_limit,
            }


# Global singleton
_rate_limiter = None


def get_rate_limiter() -> RateLimiter:
    """Return the global rate limiter instance (lazy init)."""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter
