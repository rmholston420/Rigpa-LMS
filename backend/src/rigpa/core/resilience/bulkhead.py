"""Bulkhead concurrent-call limiter (migrated from the legacy Forge-precursor bulkhead_service.py)."""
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
        Additional callers that may *wait* for a slot (0 = immediate-reject).
    name:
        Optional human-readable label.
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
        self._max_concurrent = max_concurrent
        self._max_queue = max_queue
        # _semaphore tracks running slots
        self._semaphore = asyncio.Semaphore(max_concurrent)
        # _queue_semaphore tracks running + queued slots combined
        # The test drains this directly: bh._queue_semaphore._value = 0
        self._queue_semaphore = asyncio.Semaphore(max_concurrent + max_queue)

    # ── capacity check helper ────────────────────────────────────────────────────────

    def _is_full(self) -> bool:
        """Return True when no running or queued slots remain.

        The test sets ``bh._queue_semaphore._value = 0`` to simulate a
        fully-drained semaphore, so we check ``_value`` directly.
        """
        return self._queue_semaphore._value <= 0  # type: ignore[attr-defined]

    async def _acquire(self) -> None:
        if self._is_full():
            raise BulkheadFull(
                f"Bulkhead '{self.name}' is full — request rejected"
            )
        await self._queue_semaphore.acquire()
        await self._semaphore.acquire()

    def _release(self) -> None:
        self._semaphore.release()
        self._queue_semaphore.release()

    # ── async context manager (direct: `async with bh:`) ──────────────────────

    async def __aenter__(self) -> "Bulkhead":
        await self._acquire()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        self._release()

    # ── explicit context manager (alternative: `async with bh.acquire():`) ────

    @asynccontextmanager
    async def acquire(self) -> AsyncGenerator[None, None]:
        await self._acquire()
        try:
            yield
        finally:
            self._release()
