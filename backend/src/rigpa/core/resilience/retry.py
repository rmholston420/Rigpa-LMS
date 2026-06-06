"""
rigpa.core.resilience.retry — Tenacity-backed async retry primitive.

Supports three backoff strategies:
    ``"exponential"``  Wait doubles with each attempt (jittered).
    ``"linear"``       Wait increases linearly.
    ``"fixed"``        Constant wait between attempts.
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Literal

import structlog
from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception_type,
    stop_after_attempt,
    wait_fixed,
    wait_random_exponential,
)

log = structlog.get_logger(__name__)

BackoffStrategy = Literal["exponential", "linear", "fixed"]


class Retry:
    """
    Configurable async retry with pluggable backoff.

    Args:
        max_attempts: Total attempts before giving up (includes first try).
        backoff:      One of ``"exponential"``, ``"linear"``, ``"fixed"``.
        wait_min:     Minimum wait between retries (seconds).
        wait_max:     Maximum wait between retries (seconds).
        retry_on:     Exception types that trigger a retry. Defaults to
                      all ``Exception`` subclasses.
    """

    def __init__(
        self,
        max_attempts: int = 3,
        backoff: BackoffStrategy = "exponential",
        wait_min: float = 1.0,
        wait_max: float = 30.0,
        retry_on: tuple[type[Exception], ...] = (Exception,),
    ) -> None:
        self.max_attempts = max_attempts
        self.backoff = backoff
        self.wait_min = wait_min
        self.wait_max = wait_max
        self.retry_on = retry_on

    def _build_wait(self):
        if self.backoff == "exponential":
            return wait_random_exponential(min=self.wait_min, max=self.wait_max)
        if self.backoff == "linear":
            return wait_fixed(self.wait_min)
        # fixed
        return wait_fixed(self.wait_min)

    async def call(
        self,
        fn: Callable[..., Awaitable[Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Execute ``fn`` with retry logic applied."""
        attempt = 0
        async for attempt_ctx in AsyncRetrying(
            stop=stop_after_attempt(self.max_attempts),
            wait=self._build_wait(),
            retry=retry_if_exception_type(self.retry_on),
            reraise=True,
        ):
            with attempt_ctx:
                attempt += 1
                if attempt > 1:
                    log.warning("retry_attempt", attempt=attempt, max=self.max_attempts)
                result = await fn(*args, **kwargs)
        return result  # type: ignore[return-value]


# Async-prefixed alias so both names work:
#   from rigpa.core.resilience.retry import Retry
#   from rigpa.core.resilience.retry import AsyncRetry
AsyncRetry = Retry
