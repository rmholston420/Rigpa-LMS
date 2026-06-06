"""Rate Limiter — token bucket algorithm.

Migrated from v2 tektos/rate_limiter_service.py.
Provides both a standalone async RateLimiter and an optional FastAPI dependency.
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


@dataclass
class RateLimiter:
    """Token-bucket rate limiter.

    Can be constructed directly or from a RateLimiterConfig::

        rl = RateLimiter(rate=10.0, capacity=10.0)
        rl = RateLimiter.from_config(RateLimiterConfig(rate=5.0))
    """

    rate: float
    capacity: float
    _tokens: float = field(init=False)
    _last_refill: float = field(init=False)
    _lock: asyncio.Lock = field(init=False, default_factory=asyncio.Lock)

    def __post_init__(self) -> None:
        self._tokens = self.capacity
        self._last_refill = time.monotonic()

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
