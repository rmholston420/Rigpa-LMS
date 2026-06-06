"""Bulkhead — concurrent-call limiter.  Migrated from tektos/bulkhead_service.py."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Optional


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
    name:
        Optional human-readable label (for logging / diagnostics).
    """

    def __init__(
        self,
        max_concurrent: int,
        max_queue: int = 0,
        *,
        name: Optional[str] = None,
    ) -> None:
        if max_concurrent <= 0:
            raise ValueError("max_concurrent must be > 0")
        self.name = name or "bulkhead"
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._queue_semaphore = asyncio.Semaphore(max_concurrent + max_queue)
        self._max_queue = max_queue
        self._waiting = 0
        self._lock = asyncio.Lock()

    # ── async context manager (direct usage: `async with bh:`) ────────────────

    async def __aenter__(self) -> "Bulkhead":
        await self._check_and_acquire()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        self._semaphore.release()
        async with self._lock:
            self._waiting = max(0, self._waiting - 1)

    async def _check_and_acquire(self) -> None:
        """Check capacity then acquire semaphore, raising BulkheadFull if exhausted."""
        async with self._lock:
            if self._semaphore._value == 0 and self._waiting >= self._max_queue:  # type: ignore[attr-defined]
                raise BulkheadFull(f"Bulkhead '{self.name}' is full — request rejected")
            self._waiting += 1
        await self._semaphore.acquire()

    # ── explicit context manager (alternative: `async with bh.acquire():`) ────

    @asynccontextmanager
    async def acquire(self) -> AsyncGenerator[None, None]:
        """Context manager that holds a bulkhead slot for the duration of the block."""
        await self._check_and_acquire()
        try:
            yield
        finally:
            self._semaphore.release()
            async with self._lock:
                self._waiting = max(0, self._waiting - 1)
