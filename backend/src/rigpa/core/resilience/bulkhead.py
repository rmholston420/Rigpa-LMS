"""Bulkhead — concurrency limiter to isolate failure domains.

Migrated from v2 tektos/bulkhead_service.py.
Uses asyncio.Semaphore to cap concurrent executions.

Design note: timeout=0 on asyncio.wait_for(semaphore.acquire()) is NOT
used because asyncio.Semaphore.acquire() always yields to the event loop
(even when tokens are available), causing wait_for to fire the timeout
unconditionally in Python 3.12.  Instead we check _value directly for an
immediate non-blocking test, then await acquire() without a timeout.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Callable, Coroutine


class BulkheadFull(Exception):
    """Raised when the bulkhead is at capacity and the caller cannot queue."""


@dataclass
class BulkheadConfig:
    """Configuration for a Bulkhead instance."""

    name: str = "default"
    max_concurrent: int = 10
    max_queue: int = 0


class Bulkhead:
    """Limits concurrent async calls to *max_concurrent*.

    Can be constructed directly or from a BulkheadConfig::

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
        # _semaphore gates actual concurrent execution slots.
        self._semaphore = asyncio.Semaphore(max_concurrent)
        # _queue_semaphore gates total in-flight + queued calls.
        # When _value == 0 the bulkhead is completely full.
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
        """Execute *coro_fn* within bulkhead limits.

        Raises BulkheadFull immediately (without suspending) when both the
        concurrent-execution pool and the queue are exhausted.
        """
        # Non-blocking admission check: inspect the internal counter.
        # asyncio.Semaphore stores available tokens in _value (CPython 3.10-3.13).
        if self._queue_semaphore._value == 0:  # type: ignore[attr-defined]
            raise BulkheadFull(
                f"Bulkhead '{self.name}' is full "
                f"({self.max_concurrent} concurrent, {self.max_queue} queued)."
            )

        # Tokens available — acquire and proceed.
        await self._queue_semaphore.acquire()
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
