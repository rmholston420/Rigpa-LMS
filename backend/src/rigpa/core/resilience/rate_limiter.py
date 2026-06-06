"""Token-bucket rate limiter — migrated from tektos/rate_limiter_service.py."""
from __future__ import annotations

import asyncio
import time


class RateLimitExceeded(Exception):
    """Raised when the rate limit bucket is empty."""


class RateLimiter:
    """Async token-bucket rate limiter.

    Parameters
    ----------
    rate:
        Tokens added per second.
    capacity:
        Maximum token bucket size.
    """

    def __init__(self, rate: float, capacity: float) -> None:
        if rate <= 0:
            raise ValueError("rate must be > 0")
        if capacity <= 0:
            raise ValueError("capacity must be > 0")
        self._rate = rate
        self._capacity = capacity
        self._tokens = capacity
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self, tokens: float = 1.0) -> None:
        """Consume *tokens* or raise :exc:`RateLimitExceeded`."""
        async with self._lock:
            self._refill()
            if self._tokens < tokens:
                raise RateLimitExceeded(
                    f"Rate limit exceeded: {self._tokens:.2f}/{tokens} tokens available"
                )
            self._tokens -= tokens

    async def wait(self, tokens: float = 1.0) -> None:
        """Block until *tokens* are available, then consume them."""
        while True:
            async with self._lock:
                self._refill()
                if self._tokens >= tokens:
                    self._tokens -= tokens
                    return
                wait_time = (tokens - self._tokens) / self._rate
            await asyncio.sleep(wait_time)

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)
        self._last_refill = now
