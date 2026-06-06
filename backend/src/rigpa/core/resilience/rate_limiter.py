"""Rate Limiter — token bucket algorithm.

Migrated from v2 tektos/rate_limiter_service.py.
Provides both a standalone async RateLimiter and a FastAPI dependency.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Optional


class RateLimitExceeded(Exception):
    """Raised when the rate limit bucket is exhausted."""


@dataclass
class RateLimiter:
    """Token-bucket rate limiter.

    Args:
        rate: Tokens added per second.
        capacity: Maximum token bucket size.
    """

    rate: float
    capacity: float
    _tokens: float = field(init=False)
    _last_refill: float = field(init=False)
    _lock: asyncio.Lock = field(init=False, default_factory=asyncio.Lock)

    def __post_init__(self) -> None:
        self._tokens = self.capacity
        self._last_refill = time.monotonic()

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._tokens = min(self.capacity, self._tokens + elapsed * self.rate)
        self._last_refill = now

    async def acquire(self, tokens: float = 1.0) -> None:
        """Acquire *tokens* from the bucket or raise RateLimitExceeded."""
        async with self._lock:
            self._refill()
            if self._tokens < tokens:
                raise RateLimitExceeded(
                    f"Rate limit exceeded. Available: {self._tokens:.2f}/{tokens} tokens."
                )
            self._tokens -= tokens

    async def wait(self, tokens: float = 1.0, timeout: Optional[float] = None) -> None:
        """Block until tokens are available or *timeout* elapses."""
        deadline = time.monotonic() + timeout if timeout is not None else None
        while True:
            async with self._lock:
                self._refill()
                if self._tokens >= tokens:
                    self._tokens -= tokens
                    return
                wait_for = (tokens - self._tokens) / self.rate
            if deadline is not None and time.monotonic() + wait_for > deadline:
                raise RateLimitExceeded("Rate limit wait timed out.")
            await asyncio.sleep(min(wait_for, 0.05))
