"""rigpa.core.resilience.bulkhead — asyncio.Semaphore concurrency limiter."""
from __future__ import annotations

import asyncio
from typing import Any, Callable, Awaitable


class BulkheadFull(Exception):
    """Raised when no_wait=True and the bulkhead is at capacity."""


class Bulkhead:
    def __init__(self, max_concurrent: int = 10, no_wait: bool = False) -> None:
        self.max_concurrent = max_concurrent
        self.no_wait = no_wait
        self._semaphore = asyncio.Semaphore(max_concurrent)

    async def call(self, fn: Callable[..., Awaitable[Any]], *args: Any, **kwargs: Any) -> Any:
        if self.no_wait and self._semaphore.locked():
            raise BulkheadFull(f"Bulkhead at capacity ({self.max_concurrent}).")
        async with self._semaphore:
            return await fn(*args, **kwargs)
