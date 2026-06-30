"""Decorator-based resilience API.

Provides ``@circuit_breaker``, ``@retry``, ``@timeout``, ``@rate_limit``,
and ``@bulkhead`` decorators that wrap async functions with the
corresponding resilience primitive.
"""
from __future__ import annotations

import functools
from typing import Any, Callable

from rigpa_lms.core.resilience.circuit_breaker import CircuitBreaker
from rigpa_lms.core.resilience.rate_limiter import RateLimiter
from rigpa_lms.core.resilience.retry import RetryPolicy, retry_async
from rigpa_lms.core.resilience.timeout import with_timeout
from rigpa_lms.core.resilience.bulkhead import Bulkhead


def circuit_breaker(cb: CircuitBreaker) -> Callable:
    """Wrap an async function with *cb* circuit-breaker protection.

    Example::

        cb = CircuitBreaker(name="svc", failure_threshold=5, recovery_timeout=30)

        @circuit_breaker(cb)
        async def call_external_service():
            ...
    """
    def decorator(fn: Callable) -> Callable:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await cb.call(fn, *args, **kwargs)
        return wrapper
    return decorator


def retry(
    max_attempts: int = 3,
    base_delay: float = 0.5,
    max_delay: float = 30.0,
    jitter: bool = False,
    retry_on: tuple[type[Exception], ...] = (Exception,),
) -> Callable:
    """Wrap an async function with retry logic.

    Example::

        @retry(max_attempts=3, base_delay=0.1)
        async def flaky_operation():
            ...
    """
    policy = RetryPolicy(
        max_attempts=max_attempts,
        base_delay=base_delay,
        max_delay=max_delay,
        retryable_exceptions=retry_on,
    )

    def decorator(fn: Callable) -> Callable:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await retry_async(fn, *args, policy=policy, **kwargs)
        return wrapper
    return decorator


def timeout(seconds: float) -> Callable:
    """Wrap an async function with a hard timeout.

    Example::

        @timeout(seconds=5.0)
        async def slow_operation():
            ...
    """
    def decorator(fn: Callable) -> Callable:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await with_timeout(fn, *args, timeout=seconds, **kwargs)
        return wrapper
    return decorator


def rate_limit(
    rate: float,
    burst: int = 1,
) -> Callable:
    """Wrap an async function with token-bucket rate limiting.

    A new :class:`~rigpa_lms.core.resilience.RateLimiter` is created per
    decorated function.  If you need a shared limiter across multiple
    functions, create the limiter explicitly and use it directly.

    Example::

        @rate_limit(rate=10, burst=20)
        async def limited_endpoint():
            ...
    """
    limiter = RateLimiter(rate=rate, burst=burst)

    def decorator(fn: Callable) -> Callable:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            await limiter.acquire()
            return await fn(*args, **kwargs)
        return wrapper
    return decorator


def bulkhead(
    name: str,
    max_concurrent: int = 10,
    max_queue: int = 100,
) -> Callable:
    """Wrap an async function with bulkhead concurrency limiting.

    Example::

        @bulkhead(name="db-pool", max_concurrent=5)
        async def db_query():
            ...
    """
    bh = Bulkhead(name=name, max_concurrent=max_concurrent, max_queue=max_queue)

    def decorator(fn: Callable) -> Callable:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            async with bh:
                return await fn(*args, **kwargs)
        return wrapper
    return decorator


__all__ = [
    "circuit_breaker",
    "retry",
    "timeout",
    "rate_limit",
    "bulkhead",
]
