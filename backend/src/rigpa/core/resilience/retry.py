"""rigpa.core.resilience.retry — Retry wrapper using tenacity."""
from __future__ import annotations

from typing import Any, Callable, Awaitable

from tenacity import (
    AsyncRetrying,
    RetryError,
    stop_after_attempt,
    wait_exponential,
    wait_fixed,
    wait_random_exponential,
)

__all__ = ["Retry", "RetryError"]

_STRATEGIES = {
    "exponential": lambda mn, mx: wait_exponential(min=mn, max=mx),
    "random_exponential": lambda mn, mx: wait_random_exponential(min=mn, max=mx),
    "linear": lambda mn, _: wait_fixed(mn),
    "fixed": lambda mn, _: wait_fixed(mn),
}


class Retry:
    def __init__(
        self,
        max_attempts: int = 3,
        backoff: str = "exponential",
        wait_min: float = 1.0,
        wait_max: float = 30.0,
        reraise: bool = True,
    ) -> None:
        self.max_attempts = max_attempts
        self.backoff = backoff
        self.wait_min = wait_min
        self.wait_max = wait_max
        self.reraise = reraise

    async def call(self, fn: Callable[..., Awaitable[Any]], *args: Any, **kwargs: Any) -> Any:
        wait = _STRATEGIES.get(self.backoff, _STRATEGIES["exponential"])(
            self.wait_min, self.wait_max
        )
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(self.max_attempts),
            wait=wait,
            reraise=self.reraise,
        ):
            with attempt:
                return await fn(*args, **kwargs)
