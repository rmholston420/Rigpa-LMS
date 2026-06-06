"""Rate Limiter — token bucket algorithm.

Migrated from v2 tektos/rate_limiter_service.py.
Provides both a standalone async RateLimiter and an optional FastAPI dependency.

Constructor aliases
-------------------
Tests and callers may use either the token-bucket vocabulary
(``rate``, ``capacity``) or the call-count vocabulary (``calls``, ``period``).
When ``calls`` and ``period`` are supplied:
  - ``rate``     = calls / period   (tokens per second)
  - ``capacity`` = calls            (burst = full window's allowance)
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Optional


class RateLimitExceeded(Exception):
    """Raised when the rate limit bucket is exhausted."""


@dataclass
class RateLimiterConfig:
    """Configuration for a RateLimiter instance."""

    rate: float = 10.0
    """Tokens added per second."""
    capacity: float = 10.0
    """Maximum token bucket size."""


class RateLimiter:
    """Token-bucket rate limiter.

    Accepts two construction vocabularies::

        # Token-bucket style (default)
        rl = RateLimiter(rate=10.0, capacity=10.0)

        # Call-count style (used by tests)
        rl = RateLimiter(calls=3, period=60.0)
        # → rate = 3/60 = 0.05 t/s, capacity = 3

        # From config
        rl = RateLimiter.from_config(RateLimiterConfig(rate=5.0, capacity=5.0))
    """

    def __init__(
        self,
        rate: float = 10.0,
        capacity: float = 10.0,
        # Call-count alias params
        calls: int = 0,
        period: float = 0.0,
    ) -> None:
        if calls > 0 and period > 0.0:
            # Call-count vocabulary: convert to token-bucket parameters
            self.rate = calls / period
            self.capacity = float(calls)
        else:
            self.rate = rate
            self.capacity = capacity

        self._tokens: float = self.capacity
        self._last_refill: float = time.monotonic()
        self._lock: asyncio.Lock = asyncio.Lock()

    @classmethod
    def from_config(cls, config: RateLimiterConfig) -> "RateLimiter":
        return cls(rate=config.rate, capacity=config.capacity)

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
