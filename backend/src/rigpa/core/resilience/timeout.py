"""
rigpa.core.resilience.timeout — asyncio.wait_for wrapper.
"""

from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

import structlog

log = structlog.get_logger(__name__)


class Timeout:
    """
    Wraps a coroutine with ``asyncio.wait_for``.

    Args:
        seconds: Maximum execution time before ``asyncio.TimeoutError`` is raised.
    """

    def __init__(self, seconds: float = 30.0) -> None:
        self.seconds = seconds

    async def call(
        self,
        fn: Callable[..., Awaitable[Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Execute ``fn`` with the timeout applied."""
        try:
            return await asyncio.wait_for(fn(*args, **kwargs), timeout=self.seconds)
        except asyncio.TimeoutError:
            log.warning("timeout_exceeded", seconds=self.seconds)
            raise
