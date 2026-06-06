"""
rigpa.core.resilience — Resilience primitives.

Public API — import everything from here::

    from rigpa.core.resilience import (
        # classes
        CircuitBreaker, CircuitBreakerConfig, CircuitBreakerOpen, CircuitState,
        RateLimiter, RateLimiterConfig, RateLimitExceeded,
        RetryPolicy, AsyncRetry, RetryConfig, RetryExhausted,
        TimeoutGuard, AsyncTimeout, TimeoutConfig,
        Bulkhead, BulkheadConfig, BulkheadFull,
        DeadLetterQueue,
        # decorator factories
        resilient,
        retry,
        timeout,
        with_circuit_breaker,
        with_retry,
        with_timeout,
        with_bulkhead,
        with_rate_limit,
    )
"""
from __future__ import annotations

from rigpa.core.resilience.bulkhead import Bulkhead, BulkheadConfig, BulkheadFull
from rigpa.core.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitBreakerOpen,
    CircuitState,
)
from rigpa.core.resilience.dead_letter import DeadLetterQueue
from rigpa.core.resilience.decorators import (
    RateLimitConfig,
    resilient,
    retry,
    timeout,
    with_bulkhead,
    with_circuit_breaker,
    with_rate_limit,
    with_retry,
    with_timeout,
)
from rigpa.core.resilience.rate_limiter import (
    RateLimitExceeded,
    RateLimiter,
    RateLimiterConfig,
)
from rigpa.core.resilience.retry import AsyncRetry, RetryConfig, RetryExhausted, RetryPolicy
from rigpa.core.resilience.timeout import AsyncTimeout, TimeoutConfig, TimeoutGuard

__all__ = [
    # circuit breaker
    "CircuitBreaker",
    "CircuitBreakerConfig",
    "CircuitBreakerOpen",
    "CircuitState",
    # rate limiter
    "RateLimiter",
    "RateLimiterConfig",
    "RateLimitConfig",
    "RateLimitExceeded",
    # retry
    "RetryPolicy",
    "AsyncRetry",
    "RetryConfig",
    "RetryExhausted",
    # timeout
    "TimeoutGuard",
    "AsyncTimeout",
    "TimeoutConfig",
    # bulkhead
    "Bulkhead",
    "BulkheadConfig",
    "BulkheadFull",
    # dead letter
    "DeadLetterQueue",
    # decorator factories
    "resilient",
    "retry",
    "timeout",
    "with_circuit_breaker",
    "with_retry",
    "with_timeout",
    "with_bulkhead",
    "with_rate_limit",
]
