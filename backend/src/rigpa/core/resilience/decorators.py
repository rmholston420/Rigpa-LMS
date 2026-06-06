"""
rigpa.core.resilience.decorators — composable ``@resilient(...)`` decorator
and individual ``retry`` / ``timeout`` / ``with_circuit_breaker`` /
``with_bulkhead`` / ``with_rate_limit`` decorator factories.

Composition order (outermost → innermost)::

    timeout → circuit_breaker → rate_limiter → bulkhead → retry → fn

Each primitive is optional.  Pass the corresponding config dataclass to
enable it.

Example::

    from rigpa.core.resilience import (
        resilient, RetryConfig, TimeoutConfig, CircuitBreakerConfig
    )

    @resilient(
        timeout=TimeoutConfig(seconds=5),
        retry=RetryConfig(max_attempts=3),
        circuit_breaker=CircuitBreakerConfig(failure_threshold=5),
    )
    async def call_external_api(url: str) -> dict:
        ...
"""
from __future__ import annotations

import asyncio
import functools
from typing import Any, Awaitable, Callable

import structlog

from rigpa.core.resilience.bulkhead import Bulkhead, BulkheadConfig
from rigpa.core.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitBreakerOpen,
)
from rigpa.core.resilience.rate_limiter import RateLimiter, RateLimiterConfig
from rigpa.core.resilience.retry import RetryConfig, RetryPolicy
from rigpa.core.resilience.timeout import TimeoutConfig, TimeoutGuard

log = structlog.get_logger(__name__)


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


# Alias: allows ``@retry(policy)`` syntax used in executor.py
retry = with_retry


def with_timeout(seconds: float) -> Callable:
    """Decorator: wrap an async function with a wall-clock deadline."""
    guard = TimeoutGuard(seconds=seconds)

    def decorator(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await guard.call(fn, *args, **kwargs)

        return wrapper

    return decorator


# Alias: allows ``@timeout(seconds)`` syntax used in executor.py
timeout = with_timeout


def with_circuit_breaker(cb: CircuitBreaker) -> Callable:
    """Decorator: wrap an async function with a CircuitBreaker."""

    def decorator(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await cb.call(fn, *args, **kwargs)

        return wrapper

    return decorator


def with_bulkhead(bh: Bulkhead) -> Callable:
    """Decorator: wrap an async function with a Bulkhead."""

    def decorator(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await bh.call(fn, *args, **kwargs)

        return wrapper

    return decorator


def with_rate_limit(limiter: RateLimiter) -> Callable:
    """Decorator: wrap an async function with a RateLimiter."""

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
    rate_limit: RateLimiterConfig | None = None,
    retry: RetryConfig | None = None,
    timeout: TimeoutConfig | None = None,
    bulkhead: BulkheadConfig | None = None,
    fallback: Callable[..., Awaitable[Any]] | None = None,
) -> Callable:
    """
    Composable resilience decorator.  Pass config dataclasses for each
    primitive you want enabled.

    Composition order (outermost → innermost)::
        timeout → circuit_breaker → rate_limiter → bulkhead → retry → fn
    """
    _cb = CircuitBreaker.from_config(circuit_breaker) if circuit_breaker else None
    _rl = RateLimiter.from_config(rate_limit) if rate_limit else None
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
