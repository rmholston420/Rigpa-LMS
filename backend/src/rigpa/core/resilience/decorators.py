"""
rigpa.core.resilience.decorators
──────────────────────────────────
The @resilient(...) composable decorator.

Composition order (outermost → innermost):
  timeout → circuit_breaker → rate_limiter → bulkhead → retry → fallback
"""
from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import Any, Callable, Awaitable

from rigpa.core.resilience.bulkhead import Bulkhead
from rigpa.core.resilience.circuit_breaker import CircuitBreaker
from rigpa.core.resilience.dead_letter import DeadLetterQueue
from rigpa.core.resilience.rate_limiter import RateLimiter
from rigpa.core.resilience.retry import Retry
from rigpa.core.resilience.timeout import Timeout


@dataclass
class CircuitBreakerConfig:
    threshold: int = 5
    recovery_timeout: float = 30.0
    name: str = "unnamed"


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
    no_wait: bool = False


@dataclass
class DeadLetterConfig:
    queue_name: str = "rigpa:dlq"
    max_entries: int = 1000


def resilient(
    circuit_breaker: CircuitBreakerConfig | None = None,
    rate_limit: RateLimitConfig | None = None,
    retry: RetryConfig | None = None,
    timeout: TimeoutConfig | None = None,
    bulkhead: BulkheadConfig | None = None,
    dead_letter: DeadLetterConfig | None = None,
    fallback: Callable[..., Awaitable[Any]] | None = None,
) -> Callable:
    """Composable resilience decorator. All parameters are optional."""
    _timeout = Timeout(seconds=timeout.seconds) if timeout else None
    _cb = (
        CircuitBreaker(
            threshold=circuit_breaker.threshold,
            recovery_timeout=circuit_breaker.recovery_timeout,
            name=circuit_breaker.name,
        )
        if circuit_breaker
        else None
    )
    _rl = RateLimiter(calls=rate_limit.calls, period=rate_limit.period) if rate_limit else None
    _bh = (
        Bulkhead(max_concurrent=bulkhead.max_concurrent, no_wait=bulkhead.no_wait)
        if bulkhead
        else None
    )
    _retry = (
        Retry(
            max_attempts=retry.max_attempts,
            backoff=retry.backoff,
            wait_min=retry.wait_min,
            wait_max=retry.wait_max,
        )
        if retry
        else None
    )
    _dlq = (
        DeadLetterQueue(queue_name=dead_letter.queue_name, max_entries=dead_letter.max_entries)
        if dead_letter
        else None
    )

    def decorator(fn: Callable[..., Awaitable[Any]]) -> Callable:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            async def _base() -> Any:
                return await fn(*args, **kwargs)

            async def _with_retry() -> Any:
                return await _retry.call(_base) if _retry else await _base()

            async def _with_fallback() -> Any:
                try:
                    return await _with_retry()
                except Exception:
                    if fallback:
                        return await fallback(*args, **kwargs)
                    raise

            async def _with_bulkhead() -> Any:
                return await _bh.call(_with_fallback) if _bh else await _with_fallback()

            async def _with_rl() -> Any:
                return await _rl.call(_with_bulkhead) if _rl else await _with_bulkhead()

            async def _with_cb() -> Any:
                return await _cb.call(_with_rl) if _cb else await _with_rl()

            async def _with_dlq() -> Any:
                return await _dlq.call(_with_cb) if _dlq else await _with_cb()

            return await (_timeout.call(_with_dlq) if _timeout else _with_dlq())

        return wrapper

    return decorator
