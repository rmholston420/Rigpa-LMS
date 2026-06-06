"""Bulkhead — concurrency limiter to isolate failure domains.

Migrated from v2 tektos/bulkhead_service.py.
Uses asyncio.Semaphore to cap concurrent executions.
"""
from __future__ import annotations

import asyncio
from typing import Any, Callable, Coroutine


class BulkheadFull(Exception):
    """Raised when the bulkhead is at capacity and *wait=False*."""


class Bulkhead:
    """Limits concurrent async calls to *max_concurrent*.

    Args:
        name: Descriptive name for logging.
        max_concurrent: Maximum simultaneous executions.
        max_queue: If > 0 callers beyond *max_concurrent* are queued;
                   if 0, they immediately raise BulkheadFull.
    """

    def __init__(
        self,
        name: str = "default",
        max_concurrent: int = 10,
        max_queue: int = 0,
    ) -> None:
        self.name = name
        self.max_concurrent = max_concurrent
        self.max_queue = max_queue
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._queue_semaphore = asyncio.Semaphore(max_concurrent + max_queue)

    async def call(
        self,
        coro_fn: Callable[..., Coroutine[Any, Any, Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Execute *coro_fn* within bulkhead limits."""
        if not self._queue_semaphore.locked():
            try:
                await asyncio.wait_for(self._queue_semaphore.acquire(), timeout=0)
            except asyncio.TimeoutError:
                raise BulkheadFull(
                    f"Bulkhead '{self.name}' is full ({self.max_concurrent} concurrent, "
                    f"{self.max_queue} queued)."
                )
        else:
            raise BulkheadFull(
                f"Bulkhead '{self.name}' queue is full."
            )

        async with self._semaphore:
            try:
                return await coro_fn(*args, **kwargs)
            finally:
                self._queue_semaphore.release()

    def __repr__(self) -> str:
        return (
            f"Bulkhead(name={self.name!r}, max_concurrent={self.max_concurrent}, "
            f"max_queue={self.max_queue})"
        )
