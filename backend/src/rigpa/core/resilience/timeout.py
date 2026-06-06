"""Async timeout decorator / context manager.

Migrated from v2 tektos/timeout_service.py.
Wraps asyncio.wait_for with a cleaner interface.
"""
from __future__ import annotations

import asyncio
import functools
from typing import Any, Callable, Coroutine, Optional


class TimeoutError(asyncio.TimeoutError):  # noqa: A001
    """Rigpa-scoped timeout — subclasses asyncio.TimeoutError."""


def timeout(
    seconds: float,
) -> Callable[[Callable[..., Coroutine[Any, Any, Any]]], Callable[..., Coroutine[Any, Any, Any]]]:
    """Decorator that cancels the wrapped coroutine after *seconds*.

    Usage::

        @timeout(5.0)
        async def slow_operation() -> str:
            ...
    """

    def decorator(
        fn: Callable[..., Coroutine[Any, Any, Any]],
    ) -> Callable[..., Coroutine[Any, Any, Any]]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return await asyncio.wait_for(fn(*args, **kwargs), timeout=seconds)
            except asyncio.TimeoutError as exc:
                raise TimeoutError(
                    f"{fn.__qualname__} timed out after {seconds}s"
                ) from exc

        return wrapper

    return decorator


class AsyncTimeout:
    """Async context manager alternative for ad-hoc timeout blocks."""

    def __init__(self, seconds: float) -> None:
        self._seconds = seconds
        self._task: Optional[asyncio.Task[Any]] = None

    async def __aenter__(self) -> "AsyncTimeout":
        self._task = asyncio.current_task()
        self._handle = asyncio.get_event_loop().call_later(
            self._seconds, self._cancel
        )
        return self

    def _cancel(self) -> None:
        if self._task is not None:
            self._task.cancel()

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        self._handle.cancel()
        if exc_type is asyncio.CancelledError:
            raise TimeoutError(f"Block timed out after {self._seconds}s") from exc
        return False
