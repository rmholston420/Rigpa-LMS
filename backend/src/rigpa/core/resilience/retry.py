"""Retry policy — migrated from v2 tektos/retry_service.py.

Provides two interfaces:

* ``RetryPolicy``  — callable-based with full config, used by decorators::

      policy = RetryPolicy(max_attempts=3)
      result = await policy.execute(my_fn, arg1, kwarg=v)

* ``AsyncRetry``   — simpler interface used directly in tests::

      retry = AsyncRetry(max_attempts=3, wait_min=0.0, wait_max=0.0)
      result = await retry.execute(my_fn)   # zero-arg async callable

Both are exported from ``rigpa.core.resilience``.
"""
from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine, Type


class RetryExhausted(Exception):
    """Raised when all retry attempts are consumed."""


@dataclass
class RetryConfig:
    """Configuration for a RetryPolicy instance."""

    max_attempts: int = 3
    base_delay: float = 0.5
    max_delay: float = 30.0
    exponential_base: float = 2.0
    jitter: bool = True
    retryable_exceptions: tuple[Type[Exception], ...] = field(
        default_factory=lambda: (Exception,)
    )
    # Aliases used by decorators.py RetryConfig
    wait_min: float = 0.0  # maps to base_delay when non-zero
    wait_max: float = 0.0  # maps to max_delay when non-zero

    def effective_base_delay(self) -> float:
        return self.wait_min if self.wait_min > 0.0 else self.base_delay

    def effective_max_delay(self) -> float:
        return self.wait_max if self.wait_max > 0.0 else self.max_delay


class RetryPolicy:
    """Async retry with exponential back-off.

    Usage::

        policy = RetryPolicy(max_attempts=3, base_delay=0.1)
        result = await policy.execute(my_coro_fn, arg1, kwarg=val)

        # or from config
        policy = RetryPolicy.from_config(RetryConfig(max_attempts=5))
    """

    def __init__(
        self,
        max_attempts: int = 3,
        base_delay: float = 0.5,
        max_delay: float = 30.0,
        exponential_base: float = 2.0,
        jitter: bool = True,
        retryable_exceptions: tuple[Type[Exception], ...] = (Exception,),
    ) -> None:
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.jitter = jitter
        self.retryable_exceptions = retryable_exceptions

    @classmethod
    def from_config(cls, config: RetryConfig) -> "RetryPolicy":
        return cls(
            max_attempts=config.max_attempts,
            base_delay=config.effective_base_delay(),
            max_delay=config.effective_max_delay(),
            exponential_base=config.exponential_base,
            jitter=config.jitter,
            retryable_exceptions=config.retryable_exceptions,
        )

    def _delay(self, attempt: int) -> float:
        delay = min(
            self.base_delay * (self.exponential_base ** attempt), self.max_delay
        )
        if self.jitter:
            delay *= 0.5 + random.random() * 0.5
        return delay

    async def execute(
        self,
        coro_fn: Callable[..., Coroutine[Any, Any, Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Execute *coro_fn* with retry on retryable exceptions."""
        last_exc: Exception | None = None
        for attempt in range(self.max_attempts):
            try:
                return await coro_fn(*args, **kwargs)
            except self.retryable_exceptions as exc:  # type: ignore[misc]
                last_exc = exc
                if attempt < self.max_attempts - 1:
                    await asyncio.sleep(self._delay(attempt))
        raise RetryExhausted(
            f"All {self.max_attempts} attempts failed. Last error: {last_exc}"
        ) from last_exc

    # Alias so callers can do: await policy.call(fn)
    call = execute

    def __repr__(self) -> str:
        return f"RetryPolicy(max_attempts={self.max_attempts}, base_delay={self.base_delay})"


class AsyncRetry:
    """Simpler retry class used directly in tests and lightweight call sites.

    Unlike ``RetryPolicy`` (which uses exponential back-off with full config),
    ``AsyncRetry`` uses a uniform random delay between ``wait_min`` and
    ``wait_max``.  Passing ``wait_min=0.0, wait_max=0.0`` disables all
    sleeping — ideal for fast unit tests.

    Usage::

        retry = AsyncRetry(max_attempts=3, wait_min=0.0, wait_max=0.0)
        result = await retry.execute(my_async_fn)   # zero-arg callable
    """

    def __init__(
        self,
        max_attempts: int = 3,
        wait_min: float = 1.0,
        wait_max: float = 5.0,
        retryable_exceptions: tuple[Type[Exception], ...] = (Exception,),
    ) -> None:
        self.max_attempts = max_attempts
        self.wait_min = wait_min
        self.wait_max = wait_max
        self.retryable_exceptions = retryable_exceptions

    def _delay(self) -> float:
        if self.wait_max <= 0.0:
            return 0.0
        return random.uniform(self.wait_min, self.wait_max)

    async def execute(
        self,
        coro_fn: Callable[[], Coroutine[Any, Any, Any]],
    ) -> Any:
        """Execute *coro_fn* (zero-arg async callable) with retry."""
        last_exc: Exception | None = None
        for attempt in range(self.max_attempts):
            try:
                return await coro_fn()
            except self.retryable_exceptions as exc:  # type: ignore[misc]
                last_exc = exc
                if attempt < self.max_attempts - 1:
                    delay = self._delay()
                    if delay > 0.0:
                        await asyncio.sleep(delay)
        raise last_exc  # type: ignore[misc]

    def __repr__(self) -> str:
        return f"AsyncRetry(max_attempts={self.max_attempts})"
