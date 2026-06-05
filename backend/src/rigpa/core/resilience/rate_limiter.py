"""rigpa.core.resilience.rate_limiter — Sliding-window in-process rate limiter."""
from __future__ import annotations

import asyncio
import collections
import time
from typing import Any, Callable, Awaitable


class RateLimitExceeded(Exception):
    """Raised when the call rate exceeds the configured limit."""


class RateLimiter:
    def __init__(self, calls: int = 100, period: float = 60.0) -> None:
        self.calls = calls
        self.period = period
        self._timestamps: collections.deque[float] = collections.deque()
        self._lock = asyncio.Lock()

    async def call(self, fn: Callable[..., Awaitable[Any]], *args: Any, **kwargs: Any) -> Any:
        async with self._lock:
            now = time.monotonic()
            while self._timestamps and now - self._timestamps[0] > self.period:
                self._timestamps.popleft()
            if len(self._timestamps) >= self.calls:
                raise RateLimitExceeded(
                    f"Rate limit: {self.calls} calls/{self.period}s exceeded."
                )
            self._timestamps.append(now)
        return await fn(*args, **kwargs)
