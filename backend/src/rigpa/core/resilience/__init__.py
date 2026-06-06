"""
rigpa.core.resilience — resilience primitives.

All exception classes are exported under both their canonical name
and an ``Error``-suffixed alias for import flexibility.
The retry class is exported as both ``Retry`` and ``AsyncRetry``.

Quick reference::

    from rigpa.core.resilience import (
        AsyncTimeout, RigpaTimeoutError,
        CircuitBreaker, CircuitBreakerOpen, CircuitBreakerOpenError,
        RateLimiter, RateLimitExceeded, RateLimitExceededError,
        Retry, AsyncRetry,
        resilient,
        Bulkhead,
    )
"""

from rigpa.core.resilience.timeout import (
    AsyncTimeout,
    TimeoutError as RigpaTimeoutError,
)
from rigpa.core.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerOpen,
    CircuitBreakerOpenError,
)
from rigpa.core.resilience.rate_limiter import (
    RateLimiter,
    RateLimitExceeded,
    RateLimitExceededError,
)
from rigpa.core.resilience.retry import Retry, AsyncRetry
from rigpa.core.resilience.decorators import resilient
from rigpa.core.resilience.bulkhead import Bulkhead

__all__ = [
    # Timeout
    "AsyncTimeout",
    "RigpaTimeoutError",
    # Circuit breaker
    "CircuitBreaker",
    "CircuitBreakerOpen",
    "CircuitBreakerOpenError",
    # Rate limiter
    "RateLimiter",
    "RateLimitExceeded",
    "RateLimitExceededError",
    # Retry
    "Retry",
    "AsyncRetry",
    # Decorator
    "resilient",
    # Bulkhead
    "Bulkhead",
]
