"""Tests for core/resilience — CircuitBreaker, RateLimiter, RetryPolicy, Bulkhead, DeadLetterQueue."""
from __future__ import annotations

import asyncio
import pytest

from rigpa.core.resilience import (
    Bulkhead,
    BulkheadFull,
    CircuitBreaker,
    CircuitState,
    DeadLetterItem,
    DeadLetterQueue,
    RateLimitExceeded,
    RateLimiter,
    RetryPolicy,
    RigpaTimeoutError,
    retry_async,
    with_timeout,
)
from rigpa.core.resilience.circuit_breaker import CircuitOpenError


# ── CircuitBreaker ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_circuit_breaker_starts_closed():
    cb = CircuitBreaker(name="test-cb", failure_threshold=3, recovery_timeout=60.0)
    assert cb.state == CircuitState.CLOSED


@pytest.mark.asyncio
async def test_circuit_breaker_passes_success():
    cb = CircuitBreaker(name="cb-ok", failure_threshold=3, recovery_timeout=60.0)
    result = await cb.call(asyncio.coroutine(lambda: {"ok": True})()  if False else (lambda: None), ) if False else await cb.call(lambda: asyncio.sleep(0))
    # simpler approach:
    async def noop():
        return 42
    val = await cb.call(noop)
    assert val == 42


@pytest.mark.asyncio
async def test_circuit_breaker_opens_after_threshold():
    cb = CircuitBreaker(name="cb-open", failure_threshold=2, recovery_timeout=60.0)

    async def always_fail():
        raise RuntimeError("fail")

    for _ in range(2):
        with pytest.raises(RuntimeError):
            await cb.call(always_fail)

    assert cb.state == CircuitState.OPEN


@pytest.mark.asyncio
async def test_circuit_breaker_open_rejects_calls():
    cb = CircuitBreaker(name="cb-reject", failure_threshold=1, recovery_timeout=60.0)

    async def fail():
        raise RuntimeError("x")

    with pytest.raises(RuntimeError):
        await cb.call(fail)

    with pytest.raises(CircuitOpenError):
        await cb.call(fail)


@pytest.mark.asyncio
async def test_circuit_breaker_resets_on_success():
    cb = CircuitBreaker(name="cb-reset", failure_threshold=3, recovery_timeout=60.0)

    async def ok():
        return True

    await cb.call(ok)
    assert cb._failure_count == 0


# ── RateLimiter ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_rate_limiter_allows_within_limit():
    rl = RateLimiter(rate=10, burst=10)
    for _ in range(5):
        await rl.acquire()


@pytest.mark.asyncio
async def test_rate_limiter_raises_when_exhausted():
    rl = RateLimiter(rate=1, burst=1)
    await rl.acquire()
    with pytest.raises(RateLimitExceeded):
        await rl.acquire()


# ── RetryPolicy / retry_async ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_retry_async_succeeds_first_try():
    calls = []

    async def fn():
        calls.append(1)
        return "done"

    result = await retry_async(fn, policy=RetryPolicy(max_attempts=3, base_delay=0.0))
    assert result == "done"
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_retry_async_retries_on_failure():
    attempts = []

    async def flaky():
        attempts.append(1)
        if len(attempts) < 3:
            raise ValueError("not yet")
        return "ok"

    result = await retry_async(flaky, policy=RetryPolicy(max_attempts=3, base_delay=0.0))
    assert result == "ok"
    assert len(attempts) == 3


@pytest.mark.asyncio
async def test_retry_async_raises_after_max_attempts():
    async def always_fail():
        raise RuntimeError("always")

    with pytest.raises(RuntimeError, match="always"):
        await retry_async(always_fail, policy=RetryPolicy(max_attempts=2, base_delay=0.0))


# ── with_timeout ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_with_timeout_completes():
    async def fast():
        return "fast"

    result = await with_timeout(fast, timeout=5.0)
    assert result == "fast"


@pytest.mark.asyncio
async def test_with_timeout_raises_on_exceed():
    async def slow():
        await asyncio.sleep(10)

    with pytest.raises((RigpaTimeoutError, asyncio.TimeoutError)):
        await with_timeout(slow, timeout=0.01)


# ── Bulkhead ──────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_bulkhead_allows_within_capacity():
    bh = Bulkhead(name="bh-ok", max_concurrent=3, max_queue=5)
    async with bh:
        pass  # should not raise


@pytest.mark.asyncio
async def test_bulkhead_raises_when_full():
    bh = Bulkhead(name="bh-full", max_concurrent=1, max_queue=0)
    # drain the semaphore
    acquired = []
    for _ in range(bh._queue_semaphore._value):
        bh._queue_semaphore._value = 0
        break
    with pytest.raises(BulkheadFull):
        async with bh:
            pass


# ── DeadLetterQueue ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_dead_letter_queue_enqueue_dequeue():
    dlq = DeadLetterQueue(name="dlq-test", max_size=10)
    item = DeadLetterItem(id="item-1", payload={"data": 1}, reason="test failure")
    await dlq.enqueue(item)
    assert dlq.size() == 1
    result = await dlq.dequeue()
    assert result is not None
    assert result.id == "item-1"
    assert dlq.size() == 0


@pytest.mark.asyncio
async def test_dead_letter_queue_max_size():
    dlq = DeadLetterQueue(name="dlq-limit", max_size=2)
    for i in range(2):
        await dlq.enqueue(DeadLetterItem(id=f"i{i}", payload={}, reason="r"))
    with pytest.raises(Exception):  # OverflowError or similar
        await dlq.enqueue(DeadLetterItem(id="overflow", payload={}, reason="r"))


@pytest.mark.asyncio
async def test_dead_letter_queue_dequeue_empty_returns_none():
    dlq = DeadLetterQueue(name="dlq-empty", max_size=5)
    result = await dlq.dequeue()
    assert result is None
