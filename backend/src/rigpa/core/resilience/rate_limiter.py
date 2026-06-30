"""Token-bucket rate limiter (migrated from the legacy Forge-precursor rate_limiter_service.py)."""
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
        Maximum token bucket size.  May also be supplied as *burst* for
        backward compatibility with test code.
    burst:
        Alias for *capacity*.  If both are supplied, *capacity* wins.
    """

    def __init__(
        self,
        rate: float,
        capacity: float | None = None,
        *,
        burst: float | None = None,
    ) -> None:
        if rate <= 0:
            raise ValueError("rate must be > 0")
        # Accept either keyword: capacity takes precedence over burst
        effective_capacity = capacity if capacity is not None else burst
        if effective_capacity is None:
            raise ValueError("capacity (or burst) must be provided")
        if effective_capacity <= 0:
            raise ValueError("capacity must be > 0")
        self._rate = rate
        self._capacity = effective_capacity
        self._tokens = effective_capacity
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
