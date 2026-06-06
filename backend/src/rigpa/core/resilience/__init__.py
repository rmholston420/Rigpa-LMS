"""Resilience primitives — re-exported from sub-modules.

All v2 tektos.*_service imports should be replaced with:
    from rigpa.core.resilience import CircuitBreaker, RateLimiter, retry, timeout, Bulkhead, DeadLetterQueue
"""
from rigpa.core.resilience.circuit_breaker import CircuitBreaker, CircuitState
from rigpa.core.resilience.rate_limiter import RateLimiter, RateLimitExceeded
from rigpa.core.resilience.retry import retry, RetryPolicy
from rigpa.core.resilience.timeout import timeout, TimeoutError as RigpaTimeoutError
from rigpa.core.resilience.bulkhead import Bulkhead, BulkheadFull
from rigpa.core.resilience.dead_letter import DeadLetterQueue, DeadLetter

__all__ = [
    "CircuitBreaker",
    "CircuitState",
    "RateLimiter",
    "RateLimitExceeded",
    "retry",
    "RetryPolicy",
    "timeout",
    "RigpaTimeoutError",
    "Bulkhead",
    "BulkheadFull",
    "DeadLetterQueue",
    "DeadLetter",
]
