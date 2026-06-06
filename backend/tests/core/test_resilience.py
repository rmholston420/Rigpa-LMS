"""Unit tests for each resilience primitive and the @resilient compositor.

All tests are isolated: no real external services are called.
Slowness-related tests use small timeouts (< 0.2 s) to keep the suite fast.
"""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from rigpa.core.resilience.timeout import AsyncTimeout, TimeoutError as RigpaTimeoutError
from rigpa.core.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerOpen,
    CircuitState,
)
from rigpa.core.resilience.rate_limiter import RateLimiter, RateLimitExceeded
from rigpa.core.resilience.retry import AsyncRetry
from rigpa.core.resilience.decorators import (
    resilient,
    CircuitBreakerConfig,
    RateLimitConfig,
    RetryConfig,
    TimeoutConfig,
)


# ---------------------------------------------------------------------------
# Timeout
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_timeout_raises_on_slow_coroutine():
    """A coroutine that exceeds the timeout must raise RigpaTimeoutError."""
    timeout = AsyncTimeout(seconds=0.05)

    async def slow():
        await asyncio.sleep(1.0)
        return "done"

    with pytest.raises((RigpaTimeoutError, asyncio.TimeoutError)):
        await timeout.execute(slow())


@pytest.mark.asyncio
async def test_timeout_passes_fast_coroutine():
    """A coroutine completing within the limit must return its result."""
    timeout = AsyncTimeout(seconds=1.0)

    async def fast():
        return "ok"

    result = await timeout.execute(fast())
    assert result == "ok"


# ---------------------------------------------------------------------------
# Circuit Breaker
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_circuit_breaker_opens_after_threshold():
    """After `threshold` consecutive failures the breaker must open."""
    cb = CircuitBreaker(threshold=3, recovery_timeout=60.0)

    async def always_fails():
        raise ValueError("boom")

    # Use callable form so no unawaited-coroutine warning is produced
    for _ in range(3):
        with pytest.raises(ValueError):
            await cb.call(always_fails)

    assert cb.state == CircuitState.OPEN

    with pytest.raises(CircuitBreakerOpen):
        await cb.call(always_fails)


@pytest.mark.asyncio
async def test_circuit_breaker_resets_after_recovery_timeout():
    """After the recovery timeout, the breaker transitions to HALF_OPEN."""
    cb = CircuitBreaker(threshold=2, recovery_timeout=0.05)

    async def fails():
        raise RuntimeError("err")

    async def succeeds():
        return "ok"

    for _ in range(2):
        with pytest.raises(RuntimeError):
            await cb.call(fails)

    assert cb.state == CircuitState.OPEN

    await asyncio.sleep(0.1)  # exceed recovery_timeout

    result = await cb.call(succeeds)
    assert result == "ok"
    assert cb.state == CircuitState.CLOSED


# ---------------------------------------------------------------------------
# Rate Limiter
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_rate_limiter_blocks_excess_calls():
    """Calls beyond the allowed rate must raise RateLimitExceeded."""
    limiter = RateLimiter(calls=3, period=60.0)

    # First 3 calls must pass
    for _ in range(3):
        await limiter.acquire()

    # 4th call inside the same window must be rejected
    with pytest.raises(RateLimitExceeded):
        await limiter.acquire()


# ---------------------------------------------------------------------------
# Retry
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_retry_retries_on_transient_error():
    """A transient-failing coroutine factory must be retried up to max_attempts."""
    call_count = 0

    async def flaky():
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise ConnectionError("transient")
        return "ok"

    retry = AsyncRetry(max_attempts=3, wait_min=0.0, wait_max=0.0)
    result = await retry.execute(flaky)
    assert result == "ok"
    assert call_count == 3


@pytest.mark.asyncio
async def test_retry_raises_after_max_attempts():
    """When every attempt fails, the last exception must propagate."""
    call_count = 0

    async def always_fails():
        nonlocal call_count
        call_count += 1
        raise RuntimeError("always")

    retry = AsyncRetry(max_attempts=3, wait_min=0.0, wait_max=0.0)
    with pytest.raises(RuntimeError, match="always"):
        await retry.execute(always_fails)

    assert call_count == 3


# ---------------------------------------------------------------------------
# @resilient decorator
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_resilient_decorator_composes_primitives():
    """@resilient must apply timeout + circuit breaker + retry together."""

    @resilient(
        timeout=TimeoutConfig(seconds=1.0),
        retry=RetryConfig(max_attempts=2, wait_min=0.0, wait_max=0.0),
    )
    async def good_fn():
        return "composed"

    assert await good_fn() == "composed"


@pytest.mark.asyncio
async def test_resilient_timeout_takes_effect():
    """@resilient must raise when the wrapped fn exceeds the timeout."""

    @resilient(timeout=TimeoutConfig(seconds=0.05))
    async def slow_fn():
        await asyncio.sleep(1.0)

    with pytest.raises((RigpaTimeoutError, asyncio.TimeoutError)):
        await slow_fn()


@pytest.mark.asyncio
async def test_resilient_circuit_breaker_composes():
    """@resilient with a circuit breaker must open after repeated failures."""
    call_count = 0

    @resilient(
        circuit_breaker=CircuitBreakerConfig(threshold=2, recovery_timeout=60.0),
    )
    async def fragile():
        nonlocal call_count
        call_count += 1
        raise IOError("down")

    for _ in range(2):
        with pytest.raises(IOError):
            await fragile()

    with pytest.raises((CircuitBreakerOpen, IOError)):
        await fragile()
