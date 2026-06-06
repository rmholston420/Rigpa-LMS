"""
rigpa.core.resilience — Resilience primitives.

Public API — import everything from here::

    from rigpa.core.resilience import (
        CircuitBreaker, CircuitBreakerConfig, CircuitState,
        RateLimiter, RateLimiterConfig,
        RetryPolicy, RetryConfig,
        TimeoutGuard, TimeoutConfig,
        Bulkhead, BulkheadConfig,
        DeadLetterQueue,
        with_circuit_breaker,
        with_retry,
        with_timeout,
        with_bulkhead,
        with_rate_limit,
    )

Migrated from v2 tektos/*_service.py in Layer 8 §8.5.
All ``from tektos.circuit_breaker_service import ...`` usages must be
replaced with ``from rigpa.core.resilience import ...``.
"""
from __future__ import annotations

from rigpa.core.resilience.bulkhead import Bulkhead, BulkheadConfig
from rigpa.core.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitState,
)
from rigpa.core.resilience.dead_letter import DeadLetterQueue
from rigpa.core.resilience.decorators import (
    with_bulkhead,
    with_circuit_breaker,
    with_rate_limit,
    with_retry,
    with_timeout,
)
from rigpa.core.resilience.rate_limiter import RateLimiter, RateLimiterConfig
from rigpa.core.resilience.retry import RetryConfig, RetryPolicy
from rigpa.core.resilience.timeout import TimeoutConfig, TimeoutGuard

__all__ = [
    # circuit breaker
    "CircuitBreaker",
    "CircuitBreakerConfig",
    "CircuitState",
    # rate limiter
    "RateLimiter",
    "RateLimiterConfig",
    # retry
    "RetryPolicy",
    "RetryConfig",
    # timeout
    "TimeoutGuard",
    "TimeoutConfig",
    # bulkhead
    "Bulkhead",
    "BulkheadConfig",
    # dead letter
    "DeadLetterQueue",
    # decorators
    "with_circuit_breaker",
    "with_retry",
    "with_timeout",
    "with_bulkhead",
    "with_rate_limit",
]
