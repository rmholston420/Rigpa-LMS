"""Bulkhead — concurrent-call limiter.  Migrated from tektos/bulkhead_service.py."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager


class BulkheadFull(Exception):
    """Raised when all bulkhead slots are occupied."""


class Bulkhead:
    """Limit concurrent access to a resource.

    Parameters
    ----------
    max_concurrent:
        Maximum number of in-flight coroutines.
    max_queue:
        Additional callers that may *wait* for a slot.
        Set to 0 for immediate-reject semantics.
    """

    def __init__(self, max_concurrent: int, max_queue: int = 0) -> None:
        if max_concurrent <= 0:
            raise ValueError("max_concurrent must be > 0")
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._max_queue = max_queue
        self._waiting = 0
        self._lock = asyncio.Lock()

    @asynccontextmanager
    async def acquire(self) -> AsyncGenerator[None, None]:
        """Context manager that holds a bulkhead slot for the duration of the block."""
        async with self._lock:
            if self._semaphore._value == 0 and self._waiting >= self._max_queue:  # type: ignore[attr-defined]
                raise BulkheadFull("Bulkhead is full — request rejected")
            self._waiting += 1
        try:
            async with self._semaphore:
                async with self._lock:
                    self._waiting -= 1
                yield
        except Exception:
            async with self._lock:
                self._waiting = max(0, self._waiting - 1)
            raise
