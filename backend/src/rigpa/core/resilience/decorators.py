"""
rigpa.core.resilience.decorators — composable ``@resilient(...)`` decorator
and individual decorator factories.

This module re-exports the canonical config dataclasses from their
respective primitive modules so tests can import them from one place::

    from rigpa.core.resilience.decorators import (
        CircuitBreakerConfig, RateLimitConfig, RetryConfig, TimeoutConfig,
        BulkheadConfig, resilient,
    )

Composition order (outermost → innermost)::

    timeout → circuit_breaker → rate_limiter → bulkhead → retry → fn
"""
from __future__ import annotations

import asyncio
import functools
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

import structlog

from rigpa.core.resilience.bulkhead import Bulkhead, BulkheadConfig
from rigpa.core.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitBreakerOpen,
    CircuitState,
)
from rigpa.core.resilience.rate_limiter import RateLimiter, RateLimiterConfig
from rigpa.core.resilience.retry import RetryConfig, RetryPolicy
from rigpa.core.resilience.timeout import TimeoutConfig, TimeoutGuard

log = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# RateLimitConfig alias
# Tests import ``RateLimitConfig`` from decorators (without the 'er' suffix).
# ---------------------------------------------------------------------------

@dataclass
class RateLimitConfig:
    """Alias for RateLimiterConfig used by decorators and tests."""

    calls: int = 100
    period: float = 60.0


# Re-export canonical configs so ``from rigpa.core.resilience.decorators import X`` works.
__all__ = [
    "CircuitBreakerConfig",
    "RateLimitConfig",
    "RateLimiterConfig",
    "RetryConfig",
    "TimeoutConfig",
    "BulkheadConfig",
    "resilient",
    "retry",
    "timeout",
    "with_retry",
    "with_timeout",
    "with_circuit_breaker",
    "with_bulkhead",
    "with_rate_limit",
]


# ---------------------------------------------------------------------------
# Individual decorator factories
# ---------------------------------------------------------------------------


def with_retry(policy: RetryPolicy) -> Callable:
    """Decorator: wrap an async function with a RetryPolicy."""

    def decorator(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await policy.execute(fn, *args, **kwargs)

        return wrapper

    return decorator


retry = with_retry  # @retry(policy) alias


def with_timeout(seconds: float) -> Callable:
    """Decorator: wrap an async function with a wall-clock deadline."""
    guard = TimeoutGuard(seconds=seconds)

    def decorator(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await guard.call(fn, *args, **kwargs)

        return wrapper

    return decorator


timeout = with_timeout  # @timeout(seconds) alias


def with_circuit_breaker(cb: CircuitBreaker) -> Callable:
    def decorator(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await cb.call(fn, *args, **kwargs)

        return wrapper

    return decorator


def with_bulkhead(bh: Bulkhead) -> Callable:
    def decorator(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await bh.call(fn, *args, **kwargs)

        return wrapper

    return decorator


def with_rate_limit(limiter: RateLimiter) -> Callable:
    def decorator(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            await limiter.acquire()
            return await fn(*args, **kwargs)

        return wrapper

    return decorator


# ---------------------------------------------------------------------------
# Composable @resilient(...) decorator
# ---------------------------------------------------------------------------


def resilient(
    circuit_breaker: CircuitBreakerConfig | None = None,
    rate_limit: RateLimitConfig | None = None,
    retry: RetryConfig | None = None,
    timeout: TimeoutConfig | None = None,
    bulkhead: BulkheadConfig | None = None,
    fallback: Callable[..., Awaitable[Any]] | None = None,
) -> Callable:
    """
    Composable resilience decorator.  Pass config dataclasses for the
    primitives you want enabled.

    Composition order (outermost → innermost)::
        timeout → circuit_breaker → rate_limiter → bulkhead → retry → fn
    """
    _cb = CircuitBreaker.from_config(circuit_breaker) if circuit_breaker else None
    _rl = (
        RateLimiter(calls=rate_limit.calls, period=rate_limit.period)
        if rate_limit
        else None
    )
    _retry = RetryPolicy.from_config(retry) if retry else None
    _bh = Bulkhead.from_config(bulkhead) if bulkhead else None
    _timeout_guard = TimeoutGuard.from_config(timeout) if timeout else None

    def decorator(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            async def _core() -> Any:
                if _retry:
                    return await _retry.execute(fn, *args, **kwargs)
                return await fn(*args, **kwargs)

            async def _with_bulkhead() -> Any:
                if _bh:
                    return await _bh.call(_core)
                return await _core()

            async def _with_rate_limit() -> Any:
                if _rl:
                    await _rl.acquire()
                return await _with_bulkhead()

            async def _with_cb() -> Any:
                if _cb:
                    return await _cb.call(_with_rate_limit)
                return await _with_rate_limit()

            async def _run() -> Any:
                if _timeout_guard:
                    return await _timeout_guard.call(_with_cb)
                return await _with_cb()

            try:
                return await _run()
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
