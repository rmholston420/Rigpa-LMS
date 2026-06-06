"""
rigpa.core.resilience.timeout — asyncio.wait_for wrapper.

Public API expected by tests:
    AsyncTimeout(seconds)          — context-manager / .call() interface
    TimeoutError (RigpaTimeoutError) — raised on expiry
"""

from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

import structlog

log = structlog.get_logger(__name__)


class TimeoutError(Exception):  # noqa: A001  (shadows built-in intentionally)
    """Raised when an async call exceeds its allowed duration."""


# Alias used in tests: `from rigpa.core.resilience.timeout import TimeoutError as RigpaTimeoutError`
RigpaTimeoutError = TimeoutError


class AsyncTimeout:
    """
    Wraps a coroutine with ``asyncio.wait_for``.

    Usage::

        timeout = AsyncTimeout(seconds=5.0)
        result  = await timeout.call(my_coro, arg1, arg2)

        # or as a plain helper:
        result = await AsyncTimeout(2.0).call(fetch_data, url)

    Args:
        seconds: Maximum execution time.  Raises :class:`TimeoutError` on expiry.
    """

    def __init__(self, seconds: float = 30.0) -> None:
        self.seconds = seconds

    async def call(
        self,
        fn: Callable[..., Awaitable[Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Execute *fn* with the configured timeout."""
        try:
            return await asyncio.wait_for(fn(*args, **kwargs), timeout=self.seconds)
        except asyncio.TimeoutError as exc:
            log.warning("timeout_exceeded", seconds=self.seconds)
            raise TimeoutError(
                f"Call exceeded {self.seconds}s timeout"
            ) from exc


# Backwards-compatible alias so any existing code using `Timeout` still works.
Timeout = AsyncTimeout
