"""Tests for core/resilience/decorators.py — @circuit_breaker, @rate_limit, @retry, @timeout, @bulkhead."""
from __future__ import annotations

import asyncio
import pytest

from rigpa_lms.core.resilience.circuit_breaker import CircuitBreaker, CircuitOpenError, CircuitState
from rigpa_lms.core.resilience.decorators import (
    circuit_breaker,
    rate_limit,
    retry,
    timeout,
)


# ── @circuit_breaker ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_circuit_breaker_decorator_passes():
    cb = CircuitBreaker(name="dec-cb", failure_threshold=3, recovery_timeout=60.0)

    @circuit_breaker(cb)
    async def my_fn():
        return "ok"

    assert await my_fn() == "ok"


@pytest.mark.asyncio
async def test_circuit_breaker_decorator_opens():
    cb = CircuitBreaker(name="dec-cb-open", failure_threshold=2, recovery_timeout=60.0)

    @circuit_breaker(cb)
    async def fail_fn():
        raise RuntimeError("fail")

    for _ in range(2):
        with pytest.raises(RuntimeError):
            await fail_fn()

    assert cb.state == CircuitState.OPEN


# ── @retry ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_retry_decorator_success():
    calls = []

    @retry(max_attempts=3, base_delay=0.0)
    async def fn():
        calls.append(1)
        return "done"

    result = await fn()
    assert result == "done"
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_retry_decorator_retries():
    attempts = []

    @retry(max_attempts=3, base_delay=0.0)
    async def flaky():
        attempts.append(1)
        if len(attempts) < 3:
            raise ValueError("nope")
        return "yes"

    result = await flaky()
    assert result == "yes"
    assert len(attempts) == 3


@pytest.mark.asyncio
async def test_retry_decorator_exhausted():
    @retry(max_attempts=2, base_delay=0.0)
    async def broken():
        raise RuntimeError("always broken")

    with pytest.raises(RuntimeError, match="always broken"):
        await broken()


# ── @timeout ──────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_timeout_decorator_completes():
    @timeout(seconds=5.0)
    async def fast():
        return 42

    assert await fast() == 42


@pytest.mark.asyncio
async def test_timeout_decorator_raises():
    @timeout(seconds=0.01)
    async def slow():
        await asyncio.sleep(10)

    with pytest.raises((asyncio.TimeoutError, Exception)):
        await slow()


# ── @rate_limit ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_rate_limit_decorator_allows():
    @rate_limit(rate=100, burst=100)
    async def fn():
        return True

    assert await fn() is True
