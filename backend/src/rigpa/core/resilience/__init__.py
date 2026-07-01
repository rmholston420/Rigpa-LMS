"""rigpa.core.resilience — unified resilience primitives.

All v2 *_service.py files from the Forge-precursor source tree are consolidated here.
Import from this package, never from the legacy v2 paths.
"""
from __future__ import annotations

from rigpa.core.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitState,
    CircuitOpenError,
)
from rigpa.core.resilience.rate_limiter import RateLimiter, RateLimitExceeded
from rigpa.core.resilience.retry import RetryPolicy, retry_async, AsyncRetry
from rigpa.core.resilience.timeout import (
    with_timeout,
    TimeoutError as RigpaTimeoutError,
)
from rigpa.core.resilience.bulkhead import Bulkhead, BulkheadFull
from rigpa.core.resilience.dead_letter import DeadLetterQueue, DeadLetterItem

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
