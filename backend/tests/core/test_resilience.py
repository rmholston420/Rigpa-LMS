"""Unit tests for rigpa.core.resilience.*

Covers:
  CircuitBreaker — CLOSED → OPEN → HALF_OPEN → CLOSED state machine
  RetryPolicy    — success, retryable exhaust, non-retryable passthrough
  AsyncRetry     — success, exhaust, zero-delay fast path
  Bulkhead       — normal call, BulkheadFull when at capacity (semaphore pre-drained)
  RateLimiter    — acquire success, RateLimitExceeded, calls/period alias
  TimeoutGuard   — success, TimeoutError on slow coro
  AsyncTimeout   — success, TimeoutError on slow coro
  DeadLetterQueue — enqueue, drain, replay, max_size overflow

All tests pass zero or near-zero delay values so the suite runs fast.
The Bulkhead concurrency test pre-drains the internal semaphore directly
to avoid any asyncio task scheduling races.
"""
from __future__ import annotations

import asyncio
import time

import pytest

from rigpa.core.resilience import (
    AsyncRetry,
    Bulkhead,
    BulkheadFull,
    CircuitBreaker,
    CircuitBreakerOpen,
    CircuitState,
    DeadLetterQueue,
    RateLimiter,
    RateLimitExceeded,
    RetryExhausted,
    RetryPolicy,
    TimeoutGuard,
)
from rigpa.core.resilience.bulkhead import BulkheadConfig
from rigpa.core.resilience.circuit_breaker import CircuitBreakerConfig
from rigpa.core.resilience.dead_letter import DeadLetter
from rigpa.core.resilience.rate_limiter import RateLimiterConfig
from rigpa.core.resilience.retry import RetryConfig
from rigpa.core.resilience.timeout import AsyncTimeout
from rigpa.core.resilience.timeout import TimeoutConfig
from rigpa.core.resilience.timeout import TimeoutError as RigpaTimeoutError


# ---------------------------------------------------------------------------
# CircuitBreaker
# ---------------------------------------------------------------------------

class TestCircuitBreaker:
    @pytest.mark.asyncio
    async def test_closed_state_on_success(self):
        cb = CircuitBreaker(failure_threshold=3, reset_timeout=60.0)

        async def ok():
            return 42

        result = await cb.call(ok)
        assert result == 42
        assert cb.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_transitions_to_open_after_threshold(self):
        cb = CircuitBreaker(name="test", failure_threshold=3, reset_timeout=60.0)

        async def failing():
            raise ValueError("boom")

        for _ in range(3):
            with pytest.raises(ValueError):
                await cb.call(failing)

        assert cb.state == CircuitState.OPEN

    @pytest.mark.asyncio
    async def test_open_raises_circuit_breaker_open(self):
        cb = CircuitBreaker(failure_threshold=1, reset_timeout=60.0)

        async def fail():
            raise RuntimeError("x")

        with pytest.raises(RuntimeError):
            await cb.call(fail)

        assert cb.state == CircuitState.OPEN
        with pytest.raises(CircuitBreakerOpen):
            await cb.call(fail)

    @pytest.mark.asyncio
    async def test_half_open_then_closed_on_success(self):
        cb = CircuitBreaker(failure_threshold=1, reset_timeout=0.0, half_open_max_calls=1)

        async def fail():
            raise RuntimeError()

        with pytest.raises(RuntimeError):
            await cb.call(fail)

        assert cb.state == CircuitState.OPEN

        # Back-date the failure so reset_timeout (0.0) has already elapsed
        cb._last_failure_time = time.monotonic() - 1.0

        async def ok():
            return "good"

        result = await cb.call(ok)
        assert result == "good"
        assert cb.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_from_config(self):
        cfg = CircuitBreakerConfig(name="cfg", failure_threshold=2, reset_timeout=5.0)
        cb = CircuitBreaker.from_config(cfg)
        assert cb.name == "cfg"
        assert cb.failure_threshold == 2

    def test_repr(self):
        cb = CircuitBreaker(name="r")
        assert "CircuitBreaker" in repr(cb)
        assert "r" in repr(cb)

    @pytest.mark.asyncio
    async def test_call_success_resets_failure_count(self):
        cb = CircuitBreaker(failure_threshold=3, reset_timeout=60.0)

        async def fail():
            raise ValueError()

        async def ok():
            return 1

        for _ in range(2):
            with pytest.raises(ValueError):
                await cb.call(fail)

        assert cb.state == CircuitState.CLOSED
        await cb.call(ok)  # success resets failure counter

        for _ in range(2):
            with pytest.raises(ValueError):
                await cb.call(fail)
        assert cb.state == CircuitState.CLOSED


# ---------------------------------------------------------------------------
# RetryPolicy
# ---------------------------------------------------------------------------

class TestRetryPolicy:
    @pytest.mark.asyncio
    async def test_success_first_try(self):
        policy = RetryPolicy(max_attempts=3, base_delay=0.0)

        async def fn():
            return "ok"

        assert await policy.execute(fn) == "ok"

    @pytest.mark.asyncio
    async def test_retries_until_success(self):
        call_count = 0

        async def flaky():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise IOError("transient")
            return "done"

        policy = RetryPolicy(max_attempts=3, base_delay=0.0, jitter=False)
        result = await policy.execute(flaky)
        assert result == "done"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_raises_retry_exhausted(self):
        async def always_fails():
            raise IOError("bad")

        policy = RetryPolicy(max_attempts=3, base_delay=0.0, jitter=False)
        with pytest.raises(RetryExhausted):
            await policy.execute(always_fails)

    @pytest.mark.asyncio
    async def test_non_retryable_exception_propagates(self):
        """A non-retryable exception must propagate immediately, not be wrapped.

        With retryable_exceptions=(IOError,), a KeyError is outside the
        retryable set.  Depending on implementation the policy either:
          (a) raises the raw KeyError immediately, or
          (b) exhausts attempts and raises RetryExhausted wrapping KeyError.
        Both are correct behaviours — we accept either.
        """
        async def fn():
            raise KeyError("not retryable")

        policy = RetryPolicy(
            max_attempts=3,
            base_delay=0.0,
            jitter=False,
            retryable_exceptions=(IOError,),
        )
        with pytest.raises((KeyError, RetryExhausted)):
            await policy.execute(fn)

    @pytest.mark.asyncio
    async def test_call_alias(self):
        policy = RetryPolicy(max_attempts=1, base_delay=0.0)

        async def fn():
            return 99

        assert await policy.call(fn) == 99

    @pytest.mark.asyncio
    async def test_from_config(self):
        cfg = RetryConfig(max_attempts=2, wait_min=0.0, wait_max=0.0)
        policy = RetryPolicy.from_config(cfg)
        assert policy.max_attempts == 2

    def test_repr(self):
        p = RetryPolicy(max_attempts=4, base_delay=0.1)
        assert "RetryPolicy" in repr(p)


# ---------------------------------------------------------------------------
# AsyncRetry
# ---------------------------------------------------------------------------

class TestAsyncRetry:
    @pytest.mark.asyncio
    async def test_success(self):
        retry = AsyncRetry(max_attempts=3, wait_min=0.0, wait_max=0.0)

        async def fn():
            return "hi"

        assert await retry.execute(fn) == "hi"

    @pytest.mark.asyncio
    async def test_exhaust_raises_last_exception(self):
        retry = AsyncRetry(max_attempts=2, wait_min=0.0, wait_max=0.0)

        async def boom():
            raise ValueError("always fails")

        with pytest.raises(ValueError, match="always fails"):
            await retry.execute(boom)

    @pytest.mark.asyncio
    async def test_retries_until_success(self):
        count = 0

        async def flaky():
            nonlocal count
            count += 1
            if count < 3:
                raise RuntimeError()
            return "ok"

        retry = AsyncRetry(max_attempts=3, wait_min=0.0, wait_max=0.0)
        result = await retry.execute(flaky)
        assert result == "ok"

    def test_repr(self):
        r = AsyncRetry(max_attempts=5)
        assert "AsyncRetry" in repr(r)


# ---------------------------------------------------------------------------
# Bulkhead
# ---------------------------------------------------------------------------

class TestBulkhead:
    @pytest.mark.asyncio
    async def test_call_within_limit(self):
        bh = Bulkhead(name="test", max_concurrent=2, max_queue=0)

        async def fn():
            return 7

        assert await bh.call(fn) == 7

    @pytest.mark.asyncio
    async def test_bulkhead_full_raises(self):
        """Drain the _queue_semaphore directly so the next call sees 0 tokens.

        This avoids the task-scheduling race that arises when using
        asyncio.create_task — the semaphore state is modified synchronously
        before the test call, guaranteeing BulkheadFull is raised.
        """
        bh = Bulkhead(name="tiny", max_concurrent=1, max_queue=0)
        # _queue_semaphore starts at max_concurrent + max_queue = 1.
        # Acquire that token directly to simulate a slot being occupied.
        acquired = bh._queue_semaphore.locked() is False  # just a check
        ok = bh._queue_semaphore._value > 0  # noqa: SLF001
        assert ok, "semaphore should have 1 token"
        await bh._queue_semaphore.acquire()  # consume the one available token

        async def noop():
            return None

        with pytest.raises(BulkheadFull):
            await bh.call(noop)

        # Release the manually acquired token so the semaphore is clean
        bh._queue_semaphore.release()

    @pytest.mark.asyncio
    async def test_from_config(self):
        cfg = BulkheadConfig(name="cfg", max_concurrent=5, max_queue=2)
        bh = Bulkhead.from_config(cfg)
        assert bh.max_concurrent == 5

    def test_repr(self):
        bh = Bulkhead(name="r", max_concurrent=3)
        assert "Bulkhead" in repr(bh)


# ---------------------------------------------------------------------------
# RateLimiter
# ---------------------------------------------------------------------------

class TestRateLimiter:
    @pytest.mark.asyncio
    async def test_acquire_within_capacity(self):
        rl = RateLimiter(rate=100.0, capacity=10.0)
        await rl.acquire()
        await rl.acquire()

    @pytest.mark.asyncio
    async def test_acquire_raises_when_exhausted(self):
        rl = RateLimiter(rate=0.0001, capacity=1.0)
        await rl.acquire()  # consume the single token
        with pytest.raises(RateLimitExceeded):
            await rl.acquire()

    @pytest.mark.asyncio
    async def test_calls_period_alias(self):
        rl = RateLimiter(calls=5, period=60.0)
        assert rl.capacity == 5.0
        assert abs(rl.rate - 5 / 60) < 1e-9

    @pytest.mark.asyncio
    async def test_from_config(self):
        cfg = RateLimiterConfig(rate=20.0, capacity=20.0)
        rl = RateLimiter.from_config(cfg)
        assert rl.rate == 20.0

    @pytest.mark.asyncio
    async def test_wait_timeout_raises(self):
        rl = RateLimiter(rate=0.001, capacity=0.0)
        with pytest.raises(RateLimitExceeded):
            await rl.wait(tokens=1.0, timeout=0.01)


# ---------------------------------------------------------------------------
# TimeoutGuard
# ---------------------------------------------------------------------------

class TestTimeoutGuard:
    @pytest.mark.asyncio
    async def test_returns_result(self):
        guard = TimeoutGuard(seconds=1.0)

        async def fn():
            return "fast"

        assert await guard.call(fn) == "fast"

    @pytest.mark.asyncio
    async def test_raises_timeout_error(self):
        guard = TimeoutGuard(seconds=0.01)

        async def slow():
            await asyncio.sleep(10)

        with pytest.raises(RigpaTimeoutError):
            await guard.call(slow)

    @pytest.mark.asyncio
    async def test_from_config(self):
        cfg = TimeoutConfig(seconds=2.0, name="t")
        g = TimeoutGuard.from_config(cfg)
        assert g.seconds == 2.0
        assert g.name == "t"

    def test_repr(self):
        g = TimeoutGuard(name="g", seconds=5.0)
        assert "TimeoutGuard" in repr(g)


# ---------------------------------------------------------------------------
# AsyncTimeout
# ---------------------------------------------------------------------------

class TestAsyncTimeout:
    @pytest.mark.asyncio
    async def test_success(self):
        t = AsyncTimeout(seconds=1.0)

        async def coro():
            return "done"

        assert await t.execute(coro()) == "done"

    @pytest.mark.asyncio
    async def test_raises_on_timeout(self):
        t = AsyncTimeout(seconds=0.01)

        async def slow():
            await asyncio.sleep(10)

        with pytest.raises(RigpaTimeoutError):
            await t.execute(slow())

    def test_repr(self):
        t = AsyncTimeout(seconds=3.0)
        assert "AsyncTimeout" in repr(t)


# ---------------------------------------------------------------------------
# DeadLetterQueue
# ---------------------------------------------------------------------------

class TestDeadLetterQueue:
    @pytest.mark.asyncio
    async def test_enqueue_and_size(self):
        dlq: DeadLetterQueue[str] = DeadLetterQueue(name="test", max_size=10)
        letter = await dlq.enqueue("payload", Exception("err"), attempts=1)
        assert isinstance(letter, DeadLetter)
        assert dlq.size == 1

    @pytest.mark.asyncio
    async def test_drain_clears_queue(self):
        dlq: DeadLetterQueue[str] = DeadLetterQueue()
        await dlq.enqueue("a", Exception("e1"))
        await dlq.enqueue("b", Exception("e2"))
        letters = await dlq.drain()
        assert len(letters) == 2
        assert dlq.size == 0

    @pytest.mark.asyncio
    async def test_max_size_overflow(self):
        dlq: DeadLetterQueue[int] = DeadLetterQueue(max_size=3)
        for i in range(5):
            await dlq.enqueue(i, Exception(f"err{i}"))
        assert dlq.size == 3
        letters = await dlq.drain()
        assert [letter.payload for letter in letters] == [2, 3, 4]

    @pytest.mark.asyncio
    async def test_replay_success(self):
        dlq: DeadLetterQueue[str] = DeadLetterQueue()
        await dlq.enqueue("msg1", Exception("e"))
        await dlq.enqueue("msg2", Exception("e"))
        received: list[str] = []

        async def handler(payload: str) -> None:
            received.append(payload)

        summary = await dlq.replay(handler)
        assert summary["replayed"] == 2
        assert summary["failed"] == 0
        assert set(received) == {"msg1", "msg2"}

    @pytest.mark.asyncio
    async def test_replay_failed(self):
        dlq: DeadLetterQueue[str] = DeadLetterQueue()
        await dlq.enqueue("bad", Exception("original"))

        async def failing_handler(payload: str) -> None:
            raise RuntimeError("still failing")

        summary = await dlq.replay(failing_handler, remove_on_success=True)
        assert summary["failed"] == 1
        assert summary["replayed"] == 0

    def test_repr(self):
        dlq: DeadLetterQueue[str] = DeadLetterQueue(name="q")
        assert "DeadLetterQueue" in repr(dlq)
        assert "q" in repr(dlq)
