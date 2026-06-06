"""
rigpa.core.resilience.timeout — asyncio.wait_for wrapper.

Public API expected by tests:
    AsyncTimeout(seconds)          — .call(fn, *args) or .execute(coro)
    TimeoutError (RigpaTimeoutError) — raised on expiry
"""

from __future__ import annotations

import asyncio
import inspect
from typing import Any, Awaitable, Callable, Coroutine, Union

import structlog

log = structlog.get_logger(__name__)


class TimeoutError(Exception):  # noqa: A001
    """Raised when an async call exceeds its allowed duration."""


RigpaTimeoutError = TimeoutError


class AsyncTimeout:
    """
    Wraps a coroutine with ``asyncio.wait_for``.

    Two usage styles::

        # Style 1 — pass a callable + args (preferred for retryable calls)
        result = await AsyncTimeout(2.0).call(fetch_data, url)

        # Style 2 — pass a coroutine directly (convenient one-shot)
        result = await AsyncTimeout(2.0).execute(fetch_data(url))

    Args:
        seconds: Maximum execution time.  Raises :class:`TimeoutError` on expiry.
    """

    def __init__(self, seconds: float = 30.0) -> None:
        self.seconds = seconds

    async def execute(
        self,
        coro: Coroutine[Any, Any, Any],
    ) -> Any:
        """Execute an already-created coroutine with the configured timeout."""
        try:
            return await asyncio.wait_for(coro, timeout=self.seconds)
        except asyncio.TimeoutError as exc:
            log.warning("timeout_exceeded", seconds=self.seconds)
            raise TimeoutError(f"Call exceeded {self.seconds}s timeout") from exc

    async def call(
        self,
        fn: Union[Callable[..., Awaitable[Any]], Coroutine[Any, Any, Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Execute *fn* (callable or coroutine) with the configured timeout."""
        if inspect.iscoroutine(fn):
            # Passed a coroutine directly, args/kwargs are ignored
            coro: Awaitable[Any] = fn  # type: ignore[assignment]
        else:
            coro = fn(*args, **kwargs)  # type: ignore[operator]
        try:
            return await asyncio.wait_for(coro, timeout=self.seconds)
        except asyncio.TimeoutError as exc:
            log.warning("timeout_exceeded", seconds=self.seconds)
            raise TimeoutError(f"Call exceeded {self.seconds}s timeout") from exc


# Backwards-compatible alias
Timeout = AsyncTimeout
