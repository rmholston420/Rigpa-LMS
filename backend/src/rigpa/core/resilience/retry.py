"""Retry policy (migrated from the legacy Forge-precursor retry_service.py)."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Type

logger = logging.getLogger(__name__)


@dataclass
class RetryPolicy:
    """Configurable exponential-backoff retry policy.

    Parameters
    ----------
    max_attempts:
        Total number of tries (including the first).
    base_delay:
        Initial delay in seconds before the first retry.
    max_delay:
        Upper bound for delay (seconds).
    exponential_base:
        Multiplier applied to *base_delay* each attempt.
    retryable_exceptions:
        Tuple of exception types that trigger a retry.
        Defaults to ``(Exception,)`` — retry on any error.
    """

    max_attempts: int = 3
    base_delay: float = 0.5
    max_delay: float = 30.0
    exponential_base: float = 2.0
    retryable_exceptions: tuple[Type[BaseException], ...] = field(
        default_factory=lambda: (Exception,)
    )

    def delay_for(self, attempt: int) -> float:
        """Return the sleep duration (seconds) before *attempt* (1-indexed)."""
        delay = self.base_delay * (self.exponential_base ** (attempt - 1))
        return min(delay, self.max_delay)


async def retry_async(
    func: Callable[..., Awaitable[Any]],
    *args: Any,
    policy: RetryPolicy | None = None,
    **kwargs: Any,
) -> Any:
    """Execute *func* with retry semantics defined by *policy*.

    Raises the last exception when all attempts are exhausted.
    """
    p = policy or RetryPolicy()
    last_exc: BaseException | None = None
    for attempt in range(1, p.max_attempts + 1):
        try:
            return await func(*args, **kwargs)
        except p.retryable_exceptions as exc:
            last_exc = exc
            if attempt < p.max_attempts:
                delay = p.delay_for(attempt)
                logger.warning(
                    "retry_async: attempt %d/%d failed (%s); retrying in %.2fs",
                    attempt,
                    p.max_attempts,
                    type(exc).__name__,
                    delay,
                )
                await asyncio.sleep(delay)
            else:
                logger.error(
                    "retry_async: all %d attempts exhausted (%s)",
                    p.max_attempts,
                    type(exc).__name__,
                )
    assert last_exc is not None
    raise last_exc


class AsyncRetry:
    """Callable wrapper that applies retry logic to an async function.

    Equivalent to ``retry_async`` but as a reusable object with a persistent
    policy.  Useful when the same retry configuration is applied across
    multiple call sites.

    Example::

        retrier = AsyncRetry(policy=RetryPolicy(max_attempts=5, base_delay=0.1))
        result = await retrier(my_async_fn, arg1, kwarg=val)
    """

    def __init__(self, policy: RetryPolicy | None = None) -> None:
        self.policy = policy or RetryPolicy()

    async def __call__(
        self,
        func: Callable[..., Awaitable[Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        return await retry_async(func, *args, policy=self.policy, **kwargs)

    async def run(
        self,
        func: Callable[..., Awaitable[Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Alias for ``__call__`` — provided for explicit call-site clarity."""
        return await self(func, *args, **kwargs)
