"""
rigpa.core.resilience
—————————————————————
Public surface of the resilience kernel.
Import the @resilient decorator and config dataclasses from here.
"""
from rigpa.core.resilience.bulkhead import Bulkhead, BulkheadFull
from rigpa.core.resilience.circuit_breaker import CircuitBreaker, CircuitBreakerOpen, CircuitState
from rigpa.core.resilience.dead_letter import DeadLetterQueue
from rigpa.core.resilience.decorators import (
    BulkheadConfig,
    CircuitBreakerConfig,
    DeadLetterConfig,
    RateLimitConfig,
    RetryConfig,
    TimeoutConfig,
    resilient,
)
from rigpa.core.resilience.rate_limiter import RateLimiter, RateLimitExceeded
from rigpa.core.resilience.retry import Retry, RetryError
from rigpa.core.resilience.timeout import Timeout

__all__ = [
    "resilient",
    "CircuitBreakerConfig",
    "RateLimitConfig",
    "RetryConfig",
    "TimeoutConfig",
    "BulkheadConfig",
    "DeadLetterConfig",
    "CircuitBreaker",
    "CircuitBreakerOpen",
    "CircuitState",
    "RateLimiter",
    "RateLimitExceeded",
    "Retry",
    "RetryError",
    "Timeout",
    "Bulkhead",
    "BulkheadFull",
    "DeadLetterQueue",
]
