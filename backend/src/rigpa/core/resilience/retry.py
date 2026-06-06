"""Retry with exponential back-off and jitter.

Migrated from v2 tektos/retry_service.py.
"""
from __future__ import annotations

import asyncio
import functools
import logging
import random
from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine, Tuple, Type

logger = logging.getLogger(__name__)


@dataclass
class RetryPolicy:
    """Configuration for the retry decorator.

    Args:
        max_attempts: Total attempts including the first call.
        base_delay: Initial back-off delay in seconds.
        max_delay: Cap on back-off delay.
        backoff_factor: Multiplier for each successive delay.
        jitter: If True, add random jitter to avoid thundering herd.
        retriable_exceptions: Exceptions that trigger a retry (defaults to all).
    """

    max_attempts: int = 3
    base_delay: float = 0.5
    max_delay: float = 30.0
    backoff_factor: float = 2.0
    jitter: bool = True
    retriable_exceptions: Tuple[Type[BaseException], ...] = field(
        default_factory=lambda: (Exception,)
    )

    def delay_for(self, attempt: int) -> float:
        """Compute sleep duration for *attempt* (0-indexed)."""
        delay = min(self.base_delay * (self.backoff_factor**attempt), self.max_delay)
        if self.jitter:
            delay *= random.uniform(0.5, 1.5)
        return delay


_DEFAULT_POLICY = RetryPolicy()


def retry(
    policy: RetryPolicy = _DEFAULT_POLICY,
) -> Callable[[Callable[..., Coroutine[Any, Any, Any]]], Callable[..., Coroutine[Any, Any, Any]]]:
    """Decorator — retry an async function according to *policy*.

    Usage::

        @retry(RetryPolicy(max_attempts=5, retriable_exceptions=(httpx.TransportError,)))
        async def call_api() -> dict:
            ...
    """

    def decorator(
        fn: Callable[..., Coroutine[Any, Any, Any]],
    ) -> Callable[..., Coroutine[Any, Any, Any]]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            last_exc: BaseException | None = None
            for attempt in range(policy.max_attempts):
                try:
                    return await fn(*args, **kwargs)
                except policy.retriable_exceptions as exc:  # type: ignore[misc]
                    last_exc = exc
                    if attempt < policy.max_attempts - 1:
                        delay = policy.delay_for(attempt)
                        logger.warning(
                            "Retry %d/%d for %s in %.2fs — %s",
                            attempt + 1,
                            policy.max_attempts,
                            fn.__qualname__,
                            delay,
                            exc,
                        )
                        await asyncio.sleep(delay)
            raise last_exc  # type: ignore[misc]

        return wrapper

    return decorator
