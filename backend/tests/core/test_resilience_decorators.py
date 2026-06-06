"""Tests for rigpa.core.resilience.decorators.

The decorator factories (with_retry, with_circuit_breaker, with_bulkhead,
with_timeout) each take a pre-built primitive object, not keyword config.
This file builds those objects first, then applies the decorators.
"""
from __future__ import annotations

import asyncio

import pytest

from rigpa.core.resilience import (
    Bulkhead,
    CircuitBreaker,
    RetryExhausted,
    RetryPolicy,
)
from rigpa.core.resilience.decorators import (
    with_bulkhead,
    with_circuit_breaker,
    with_retry,
    with_timeout,
)
from rigpa.core.resilience.timeout import TimeoutError as RigpaTimeoutError


class TestWithRetryDecorator:
    @pytest.mark.asyncio
    async def test_success(self):
        policy = RetryPolicy(max_attempts=3, base_delay=0.0)

        @with_retry(policy)
        async def fn():
            return "ok"

        assert await fn() == "ok"

    @pytest.mark.asyncio
    async def test_retries_on_failure(self):
        count = 0
        policy = RetryPolicy(max_attempts=3, base_delay=0.0, jitter=False)

        @with_retry(policy)
        async def flaky():
            nonlocal count
            count += 1
            if count < 3:
                raise IOError()
            return count

        assert await flaky() == 3

    @pytest.mark.asyncio
    async def test_exhausted_raises(self):
        policy = RetryPolicy(max_attempts=2, base_delay=0.0, jitter=False)

        @with_retry(policy)
        async def always_fails():
            raise IOError("bad")

        with pytest.raises(RetryExhausted):
            await always_fails()


class TestWithTimeoutDecorator:
    @pytest.mark.asyncio
    async def test_success(self):
        @with_timeout(1.0)
        async def fn():
            return "fast"

        assert await fn() == "fast"

    @pytest.mark.asyncio
    async def test_timeout_raises(self):
        @with_timeout(0.01)
        async def slow():
            await asyncio.sleep(10)

        with pytest.raises(RigpaTimeoutError):
            await slow()


class TestWithCircuitBreakerDecorator:
    @pytest.mark.asyncio
    async def test_success(self):
        cb = CircuitBreaker(failure_threshold=3, reset_timeout=60.0)

        @with_circuit_breaker(cb)
        async def fn():
            return 42

        assert await fn() == 42

    @pytest.mark.asyncio
    async def test_open_circuit_raises(self):
        from rigpa.core.resilience import CircuitBreakerOpen

        cb = CircuitBreaker(failure_threshold=1, reset_timeout=60.0)

        @with_circuit_breaker(cb)
        async def fail():
            raise RuntimeError("boom")

        with pytest.raises(RuntimeError):
            await fail()

        from rigpa.core.resilience import CircuitState
        assert cb.state == CircuitState.OPEN

        with pytest.raises(CircuitBreakerOpen):
            await fail()


class TestWithBulkheadDecorator:
    @pytest.mark.asyncio
    async def test_success(self):
        bh = Bulkhead(name="deco", max_concurrent=5, max_queue=0)

        @with_bulkhead(bh)
        async def fn():
            return "done"

        assert await fn() == "done"

    @pytest.mark.asyncio
    async def test_full_raises(self):
        from rigpa.core.resilience import BulkheadFull

        bh = Bulkhead(name="tiny", max_concurrent=1, max_queue=0)
        # Pre-drain the queue semaphore to force BulkheadFull immediately
        await bh._queue_semaphore.acquire()

        @with_bulkhead(bh)
        async def fn():
            return None

        with pytest.raises(BulkheadFull):
            await fn()

        bh._queue_semaphore.release()
