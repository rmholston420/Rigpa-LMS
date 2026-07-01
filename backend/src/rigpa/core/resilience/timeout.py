"""Async timeout wrapper (migrated from the legacy Forge-precursor timeout_service.py)."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any


class TimeoutError(asyncio.TimeoutError):  # noqa: A001
    """Raised by :func:`with_timeout` when the deadline is exceeded."""


async def with_timeout(
    func: Callable[..., Awaitable[Any]],
    *args: Any,
    timeout: float,
    **kwargs: Any,
) -> Any:
    """Await *func* with a hard *timeout* (seconds).

    Raises
    ------
    TimeoutError
        If the coroutine does not complete within *timeout* seconds.
    """
    try:
        return await asyncio.wait_for(func(*args, **kwargs), timeout=timeout)
    except asyncio.TimeoutError as exc:
        raise TimeoutError(
            f"{func.__qualname__} exceeded timeout of {timeout}s"
        ) from exc
