"""
rigpa.core.resilience.bulkhead — Semaphore-based concurrency limiter.

A bulkhead prevents a single caller from consuming all available resources
by capping concurrent executions.
"""

from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

import structlog

log = structlog.get_logger(__name__)


class BulkheadFull(Exception):
    """Raised when the bulkhead has no available slots."""

    def __init__(self, max_concurrent: int) -> None:
        super().__init__(f"Bulkhead full: max {max_concurrent} concurrent calls")


class Bulkhead:
    """
    Limit the number of concurrently executing coroutines.

    Args:
        max_concurrent: Maximum simultaneous executions.
    """

    def __init__(self, max_concurrent: int = 10) -> None:
        self.max_concurrent = max_concurrent
        self._semaphore = asyncio.Semaphore(max_concurrent)

    async def call(
        self,
        fn: Callable[..., Awaitable[Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """
        Execute ``fn`` under the bulkhead semaphore.

        Raises:
            BulkheadFull: If the semaphore cannot be acquired immediately.
        """
        acquired = self._semaphore._value > 0  # non-blocking check
        if not acquired:
            raise BulkheadFull(self.max_concurrent)

        async with self._semaphore:
            log.debug(
                "bulkhead_executing",
                active=self.max_concurrent - self._semaphore._value,
                max=self.max_concurrent,
            )
            return await fn(*args, **kwargs)
