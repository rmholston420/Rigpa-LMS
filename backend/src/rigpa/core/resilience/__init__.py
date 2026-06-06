"""
rigpa.core.resilience — resilience primitives.

Public re-exports so callers can do::

    from rigpa.core.resilience import AsyncTimeout, CircuitBreaker, RateLimiter, AsyncRetry
"""

from rigpa.core.resilience.timeout import AsyncTimeout, TimeoutError as RigpaTimeoutError
from rigpa.core.resilience.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError
from rigpa.core.resilience.rate_limiter import RateLimiter, RateLimitExceededError
from rigpa.core.resilience.retry import AsyncRetry
from rigpa.core.resilience.decorators import resilient
from rigpa.core.resilience.bulkhead import Bulkhead

__all__ = [
    "AsyncTimeout",
    "RigpaTimeoutError",
    "CircuitBreaker",
    "CircuitBreakerOpenError",
    "RateLimiter",
    "RateLimitExceededError",
    "AsyncRetry",
    "resilient",
    "Bulkhead",
]
