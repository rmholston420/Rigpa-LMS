"""rigpa_lms.core.resilience — unified resilience primitives.

All v2 tektos/*_service.py files are consolidated here.
Import from this package, never from legacy tektos paths.
"""
from __future__ import annotations

from rigpa_lms.core.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitState,
    CircuitOpenError,
)
from rigpa_lms.core.resilience.rate_limiter import RateLimiter, RateLimitExceeded
from rigpa_lms.core.resilience.retry import RetryPolicy, retry_async, AsyncRetry
from rigpa_lms.core.resilience.timeout import (
    with_timeout,
    TimeoutError as RigpaTimeoutError,
)
from rigpa_lms.core.resilience.bulkhead import Bulkhead, BulkheadFull
from rigpa_lms.core.resilience.dead_letter import DeadLetterQueue, DeadLetterItem

# Backward-compat alias — v2 used CircuitBreakerOpen; v3 canonical is CircuitOpenError
CircuitBreakerOpen = CircuitOpenError

__all__ = [
    # Circuit breaker
    "CircuitBreaker",
    "CircuitState",
    "CircuitOpenError",
    "CircuitBreakerOpen",
    # Rate limiter
    "RateLimiter",
    "RateLimitExceeded",
    # Retry
    "RetryPolicy",
    "retry_async",
    "AsyncRetry",
    # Timeout
    "with_timeout",
    "RigpaTimeoutError",
    # Bulkhead
    "Bulkhead",
    "BulkheadFull",
    # Dead letter
    "DeadLetterQueue",
    "DeadLetterItem",
]
