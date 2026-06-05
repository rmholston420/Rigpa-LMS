"""
rigpa.core.resilience — Composable async resilience primitives.

Public API
----------
:func:`resilient`         Composable decorator
:class:`CircuitBreaker`   Three-state circuit breaker
:class:`RateLimiter`      Sliding-window rate limiter
:class:`Retry`            Tenacity-backed retry
:class:`Timeout`          asyncio.wait_for wrapper
:class:`Bulkhead`         Semaphore-based concurrency limiter
:class:`DeadLetterQueue`  Redis-backed dead-letter writer
"""

from rigpa.core.resilience.bulkhead import Bulkhead
from rigpa.core.resilience.circuit_breaker import CircuitBreaker, CircuitBreakerOpen
from rigpa.core.resilience.dead_letter import DeadLetterQueue
from rigpa.core.resilience.decorators import (
    CircuitBreakerConfig,
    RateLimitConfig,
    RetryConfig,
    TimeoutConfig,
    resilient,
)
from rigpa.core.resilience.rate_limiter import RateLimiter
from rigpa.core.resilience.retry import Retry
from rigpa.core.resilience.timeout import Timeout

__all__ = [
    "resilient",
    "CircuitBreakerConfig",
    "RateLimitConfig",
    "RetryConfig",
    "TimeoutConfig",
    "CircuitBreaker",
    "CircuitBreakerOpen",
    "RateLimiter",
    "Retry",
    "Timeout",
    "Bulkhead",
    "DeadLetterQueue",
]
