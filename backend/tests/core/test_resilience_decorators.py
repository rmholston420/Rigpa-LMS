"""Tests for rigpa.core.resilience.decorators — the composed decorator helpers."""
from __future__ import annotations

import asyncio

import pytest

from rigpa.core.resilience.decorators import (
    with_circuit_breaker,
    with_retry,
    with_timeout,
    with_bulkhead,
)


class TestWithRetryDecorator:
    @pytest.mark.asyncio
    async def test_success(self):
        @with_retry(max_attempts=3, base_delay=0.0)
        async def fn():
            return "ok"

        assert await fn() == "ok"

    @pytest.mark.asyncio
    async def test_retries_on_failure(self):
        count = 0

        @with_retry(max_attempts=3, base_delay=0.0)
        async def flaky():
            nonlocal count
            count += 1
            if count < 3:
                raise IOError()
            return count

        result = await flaky()
        assert result == 3


class TestWithTimeoutDecorator:
    @pytest.mark.asyncio
    async def test_success(self):
        @with_timeout(seconds=1.0)
        async def fn():
            return "fast"

        assert await fn() == "fast"

    @pytest.mark.asyncio
    async def test_timeout_raises(self):
        from rigpa.core.resilience.timeout import TimeoutError as RTE

        @with_timeout(seconds=0.01)
        async def slow():
            await asyncio.sleep(10)

        with pytest.raises(RTE):
            await slow()


class TestWithCircuitBreakerDecorator:
    @pytest.mark.asyncio
    async def test_success(self):
        @with_circuit_breaker(failure_threshold=3)
        async def fn():
            return 42

        assert await fn() == 42


class TestWithBulkheadDecorator:
    @pytest.mark.asyncio
    async def test_success(self):
        @with_bulkhead(max_concurrent=5)
        async def fn():
            return "done"

        assert await fn() == "done"
