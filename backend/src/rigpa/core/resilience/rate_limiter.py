"""
rigpa.core.resilience.rate_limiter — Async sliding-window rate limiter.

Keeps a deque of call timestamps and rejects calls that would exceed
the configured ``calls`` limit within the rolling ``period`` window.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from typing import Any, Awaitable, Callable

import structlog

log = structlog.get_logger(__name__)


class RateLimitExceeded(Exception):
    """Raised when the rate limit is exceeded."""

    def __init__(self, calls: int, period: float) -> None:
        super().__init__(f"Rate limit exceeded: {calls} calls per {period}s")


# Error-suffixed alias so both names work:
#   from rigpa.core.resilience.rate_limiter import RateLimitExceeded
#   from rigpa.core.resilience.rate_limiter import RateLimitExceededError
RateLimitExceededError = RateLimitExceeded


class RateLimiter:
    """
    Async sliding-window rate limiter.

    Args:
        calls:  Maximum number of calls allowed within ``period``.
        period: Window size in seconds.
    """

    def __init__(self, calls: int = 100, period: float = 60.0) -> None:
        self.calls = calls
        self.period = period
        self._timestamps: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        """
        Acquire a rate-limit slot.

        Raises:
            RateLimitExceeded: If the limit has been reached.
        """
        async with self._lock:
            now = time.monotonic()
            cutoff = now - self.period
            # Evict stale timestamps outside the window
            while self._timestamps and self._timestamps[0] <= cutoff:
                self._timestamps.popleft()

            if len(self._timestamps) >= self.calls:
                raise RateLimitExceeded(self.calls, self.period)

            self._timestamps.append(now)

    async def call(
        self,
        fn: Callable[..., Awaitable[Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Acquire a slot then execute ``fn``."""
        await self.acquire()
        return await fn(*args, **kwargs)
