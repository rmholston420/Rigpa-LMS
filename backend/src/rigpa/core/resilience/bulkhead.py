"""Bulkhead — concurrency limiter to isolate failure domains.

Migrated from v2 tektos/bulkhead_service.py.
Uses asyncio.Semaphore to cap concurrent executions.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine


class BulkheadFull(Exception):
    """Raised when the bulkhead is at capacity and wait=False."""


@dataclass
class BulkheadConfig:
    """Configuration for a Bulkhead instance."""

    name: str = "default"
    max_concurrent: int = 10
    max_queue: int = 0


class Bulkhead:
    """Limits concurrent async calls to *max_concurrent*.

    Can be constructed directly with keyword args or from a BulkheadConfig::

        bh = Bulkhead(name="db", max_concurrent=5)
        bh = Bulkhead.from_config(BulkheadConfig(name="db", max_concurrent=5))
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

    @classmethod
    def from_config(cls, config: BulkheadConfig) -> "Bulkhead":
        return cls(
            name=config.name,
            max_concurrent=config.max_concurrent,
            max_queue=config.max_queue,
        )

    async def call(
        self,
        coro_fn: Callable[..., Coroutine[Any, Any, Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Execute *coro_fn* within bulkhead limits."""
        try:
            await asyncio.wait_for(self._queue_semaphore.acquire(), timeout=0)
        except asyncio.TimeoutError:
            raise BulkheadFull(
                f"Bulkhead '{self.name}' is full "
                f"({self.max_concurrent} concurrent, {self.max_queue} queued)."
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
