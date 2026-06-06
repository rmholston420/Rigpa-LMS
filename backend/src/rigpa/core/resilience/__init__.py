"""rigpa.core.resilience — unified resilience primitives.

All v2 tektos/*_service.py files are consolidated here.
Import from this package, never from legacy tektos paths.
"""
from rigpa.core.resilience.circuit_breaker import CircuitBreaker, CircuitState
from rigpa.core.resilience.rate_limiter import RateLimiter, RateLimitExceeded
from rigpa.core.resilience.retry import RetryPolicy, retry_async
from rigpa.core.resilience.timeout import with_timeout, TimeoutError as RigpaTimeoutError
from rigpa.core.resilience.bulkhead import Bulkhead, BulkheadFull
from rigpa.core.resilience.dead_letter import DeadLetterQueue, DeadLetterItem

__all__ = [
    "CircuitBreaker",
    "CircuitState",
    "RateLimiter",
    "RateLimitExceeded",
    "RetryPolicy",
    "retry_async",
    "with_timeout",
    "RigpaTimeoutError",
    "Bulkhead",
    "BulkheadFull",
    "DeadLetterQueue",
    "DeadLetterItem",
]
