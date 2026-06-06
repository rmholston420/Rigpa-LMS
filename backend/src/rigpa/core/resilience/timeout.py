"""Timeout guard — migrated from v2 tektos/timeout_service.py.

Wraps async callables with asyncio.wait_for.

Provides two interfaces:

* ``TimeoutGuard``   — callable-based: ``await guard.call(fn, *args)``
* ``AsyncTimeout``   — coroutine-based: ``await timeout.execute(coro)``

Both are exported from ``rigpa.core.resilience``.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Callable, Coroutine


class TimeoutError(asyncio.TimeoutError):
    """Raised when the guarded coroutine exceeds its deadline."""


@dataclass
class TimeoutConfig:
    """Configuration for TimeoutGuard / AsyncTimeout."""

    seconds: float = 30.0
    name: str = "default"


class TimeoutGuard:
    """Wraps an async *callable* with a wall-clock deadline.

    Usage::

        guard = TimeoutGuard(seconds=5.0)
        result = await guard.call(my_coro_fn, arg1)
    """

    def __init__(self, seconds: float = 30.0, name: str = "default") -> None:
        self.seconds = seconds
        self.name = name

    @classmethod
    def from_config(cls, config: TimeoutConfig) -> "TimeoutGuard":
        return cls(seconds=config.seconds, name=config.name)

    async def call(
        self,
        coro_fn: Callable[..., Coroutine[Any, Any, Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Execute *coro_fn* or raise TimeoutError after *self.seconds*."""
        try:
            return await asyncio.wait_for(coro_fn(*args, **kwargs), timeout=self.seconds)
        except asyncio.TimeoutError as exc:
            raise TimeoutError(
                f"TimeoutGuard '{self.name}' exceeded {self.seconds}s deadline."
            ) from exc

    def __repr__(self) -> str:
        return f"TimeoutGuard(name={self.name!r}, seconds={self.seconds})"


class AsyncTimeout:
    """Wraps an already-created *coroutine* with a wall-clock deadline.

    Unlike ``TimeoutGuard`` (which takes a callable + args), ``AsyncTimeout``
    accepts a coroutine object directly — the pattern used in tests::

        timeout = AsyncTimeout(seconds=0.05)
        result  = await timeout.execute(some_coro_fn())   # note: called already

    Raises ``TimeoutError`` (subclass of ``asyncio.TimeoutError``) when the
    deadline is exceeded.
    """

    def __init__(self, seconds: float = 30.0) -> None:
        self.seconds = seconds

    async def execute(self, coro: Coroutine[Any, Any, Any]) -> Any:
        """Await *coro* with a timeout.  Raises ``TimeoutError`` on expiry."""
        try:
            return await asyncio.wait_for(coro, timeout=self.seconds)
        except asyncio.TimeoutError as exc:
            raise TimeoutError(
                f"AsyncTimeout exceeded {self.seconds}s deadline."
            ) from exc

    def __repr__(self) -> str:
        return f"AsyncTimeout(seconds={self.seconds})"
