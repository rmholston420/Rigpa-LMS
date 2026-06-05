"""
rigpa.core.resilience.decorators — ``@resilient(...)`` composable decorator.

Wraps an async function with resilience primitives applied in this
deterministic order:

    timeout → circuit_breaker → rate_limiter → retry → (fallback on error)

Each primitive is optional. Pass the corresponding config dataclass to
enable it.

Example::

    @resilient(
        timeout=TimeoutConfig(seconds=5),
        retry=RetryConfig(max_attempts=3, backoff="exponential"),
        circuit_breaker=CircuitBreakerConfig(threshold=5),
    )
    async def call_external_api(url: str) -> dict:
        ...
"""

from __future__ import annotations

import asyncio
import functools
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import structlog

from rigpa.core.resilience.bulkhead import Bulkhead
from rigpa.core.resilience.circuit_breaker import CircuitBreaker, CircuitBreakerOpen
from rigpa.core.resilience.rate_limiter import RateLimiter
from rigpa.core.resilience.retry import Retry

log = structlog.get_logger(__name__)


@dataclass
class CircuitBreakerConfig:
    threshold: int = 5
    recovery_timeout: float = 30.0
    name: str = "default"


@dataclass
class RateLimitConfig:
    calls: int = 100
    period: float = 60.0


@dataclass
class RetryConfig:
    max_attempts: int = 3
    backoff: str = "exponential"
    wait_min: float = 1.0
    wait_max: float = 30.0


@dataclass
class TimeoutConfig:
    seconds: float = 30.0


@dataclass
class BulkheadConfig:
    max_concurrent: int = 10


def resilient(
    circuit_breaker: CircuitBreakerConfig | None = None,
    rate_limit: RateLimitConfig | None = None,
    retry: RetryConfig | None = None,
    timeout: TimeoutConfig | None = None,
    bulkhead: BulkheadConfig | None = None,
    fallback: Callable[..., Awaitable[Any]] | None = None,
) -> Callable:
    """
    Return a decorator that wraps an async function with the specified
    resilience primitives.

    Composition order (outermost → innermost):
        timeout → circuit_breaker → rate_limiter → retry → fn → fallback
    """
    # Build primitive instances once at decoration time (not per call)
    _cb = (
        CircuitBreaker(
            name=circuit_breaker.name,
            threshold=circuit_breaker.threshold,
            recovery_timeout=circuit_breaker.recovery_timeout,
        )
        if circuit_breaker
        else None
    )
    _rl = (
        RateLimiter(calls=rate_limit.calls, period=rate_limit.period)
        if rate_limit
        else None
    )
    _retry = (
        Retry(
            max_attempts=retry.max_attempts,
            backoff=retry.backoff,  # type: ignore[arg-type]
            wait_min=retry.wait_min,
            wait_max=retry.wait_max,
        )
        if retry
        else None
    )
    _bulkhead = (
        Bulkhead(max_concurrent=bulkhead.max_concurrent) if bulkhead else None
    )
    _timeout_secs: float | None = timeout.seconds if timeout else None

    def decorator(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            async def _core() -> Any:
                """The innermost call, optionally wrapped in retry."""
                if _retry:
                    return await _retry.call(fn, *args, **kwargs)
                return await fn(*args, **kwargs)

            async def _with_rate_limit() -> Any:
                if _rl:
                    await _rl.acquire()
                return await _core()

            async def _with_cb() -> Any:
                if _cb:
                    return await _cb.call(_with_rate_limit)
                return await _with_rate_limit()

            async def _with_bulkhead() -> Any:
                if _bulkhead:
                    return await _bulkhead.call(_with_cb)
                return await _with_cb()

            try:
                if _timeout_secs is not None:
                    return await asyncio.wait_for(
                        _with_bulkhead(), timeout=_timeout_secs
                    )
                return await _with_bulkhead()
            except Exception as exc:
                if fallback:
                    log.warning(
                        "resilient_fallback_triggered",
                        fn=fn.__name__,
                        error=str(exc),
                    )
                    return await fallback(*args, **kwargs)
                raise

        return wrapper

    return decorator
