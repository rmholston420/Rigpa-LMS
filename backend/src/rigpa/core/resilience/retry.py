"""Retry policy — migrated from v2 tektos/retry_service.py.

Exponential back-off with jitter via tenacity.
"""
from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine, Sequence, Type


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
            base_delay=config.base_delay,
            max_delay=config.max_delay,
            exponential_base=config.exponential_base,
            jitter=config.jitter,
            retryable_exceptions=config.retryable_exceptions,
        )

    def _delay(self, attempt: int) -> float:
        delay = min(self.base_delay * (self.exponential_base**attempt), self.max_delay)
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
            except self.retryable_exceptions as exc:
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
