"""
tests/core/test_coverage_boost.py

Pure-unit tests for core modules with no external service dependencies.
Every test is written against the *actual* API signatures in src/.
"""
from __future__ import annotations

import asyncio
import time
from datetime import timedelta
from types import SimpleNamespace

import pytest
from jose import JWTError
from starlette.requests import Request

from rigpa_lms.core.auth.dependencies import get_current_user
from rigpa_lms.core.auth.jwt import (
    TokenError,
    TokenExpiredError,
    create_access_token,
    decode_access_token,
    decode_token,
    extract_subject,
)
from rigpa_lms.core.config import Settings
from rigpa_lms.core.resilience.bulkhead import Bulkhead, BulkheadFull
from rigpa_lms.core.resilience.circuit_breaker import CircuitBreaker, CircuitOpenError, CircuitState
from rigpa_lms.core.resilience.rate_limiter import RateLimitExceeded, RateLimiter
from rigpa_lms.core.resilience.retry import AsyncRetry, RetryPolicy, retry_async
from rigpa_lms.core.resilience.timeout import with_timeout
from rigpa_lms.core.security import hash_password, verify_password

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_request(user_id: str | None = "test-user") -> Request:
    scope = {"type": "http", "method": "GET", "path": "/", "headers": []}
    req = Request(scope)
    if user_id is not None:
        req.state.user_id = user_id
    return req


# ---------------------------------------------------------------------------
# Settings / config
# Actual fields: rigpa_env, secret_key, jwt_algorithm,
#                access_token_expire_minutes, rigpa_cors_origins,
#                database_url, is_production (property)
# ---------------------------------------------------------------------------


class TestSettings:
    def test_defaults_are_sane(self) -> None:
        s = Settings()
        assert s.jwt_algorithm == "HS256"
        assert s.access_token_expire_minutes > 0
        assert isinstance(s.rigpa_cors_origins, list)

    def test_is_production_false_by_default(self) -> None:
        s = Settings()
        # Default rigpa_env is 'development'
        assert s.is_production is False

    def test_is_production_true_when_rigpa_env_production(self) -> None:
        s = Settings(rigpa_env="production")
        assert s.is_production is True

    def test_cors_origins_is_list(self) -> None:
        s = Settings()
        assert isinstance(s.rigpa_cors_origins, list)
        assert len(s.rigpa_cors_origins) >= 1

    def test_cors_origins_parses_comma_separated(self) -> None:
        s = Settings(rigpa_cors_origins="http://a.test,http://b.test")  # type: ignore[arg-type]
        assert "http://a.test" in s.rigpa_cors_origins
        assert "http://b.test" in s.rigpa_cors_origins

    def test_neurolink_disabled_by_default(self) -> None:
        s = Settings()
        assert s.neurolink_enabled is False
        assert s.neurolink_hardware is False


# ---------------------------------------------------------------------------
# Security: password hashing
# ---------------------------------------------------------------------------


class TestSecurity:
    def test_hash_is_not_plaintext(self) -> None:
        pw = "hunter2"
        assert hash_password(pw) != pw

    def test_verify_correct_password(self) -> None:
        pw = "correct-horse-battery-staple"
        assert verify_password(pw, hash_password(pw)) is True

    def test_verify_wrong_password(self) -> None:
        assert verify_password("wrong", hash_password("right")) is False

    def test_two_hashes_differ(self) -> None:
        pw = "same"
        assert hash_password(pw) != hash_password(pw)


# ---------------------------------------------------------------------------
# JWT: encode / decode / error paths
# ---------------------------------------------------------------------------


class TestJWT:
    def test_round_trip(self) -> None:
        token = create_access_token({"sub": "user42"})
        assert decode_access_token(token)["sub"] == "user42"

    def test_extra_claims_preserved(self) -> None:
        token = create_access_token({"sub": "u1", "role": "admin"})
        assert decode_access_token(token)["role"] == "admin"

    def test_expired_raises_token_expired_error(self) -> None:
        token = create_access_token({"sub": "u1"}, expires_delta=timedelta(seconds=-1))
        with pytest.raises(TokenExpiredError):
            decode_access_token(token)

    def test_tampered_raises_token_error(self) -> None:
        token = create_access_token({"sub": "u1"})
        with pytest.raises(TokenError):
            decode_access_token(token[:-4] + "XXXX")

    def test_garbage_raises_token_error(self) -> None:
        with pytest.raises(TokenError):
            decode_access_token("not.a.jwt")

    def test_extract_subject_returns_sub(self) -> None:
        token = create_access_token({"sub": "alice"})
        assert extract_subject(token) == "alice"

    def test_extract_subject_missing_sub_raises(self) -> None:
        token = create_access_token({"data": "no-sub"})
        with pytest.raises(TokenError, match="missing or invalid 'sub'"):
            extract_subject(token)

    def test_decode_token_low_level_round_trip(self) -> None:
        token = create_access_token({"sub": "raw"})
        assert decode_token(token)["sub"] == "raw"

    def test_decode_token_bad_raises_jwterror(self) -> None:
        with pytest.raises(JWTError):
            decode_token("bad.token.value")


# ---------------------------------------------------------------------------
# Auth dependency
# ---------------------------------------------------------------------------


class TestGetCurrentUser:
    def test_returns_namespace_with_id(self) -> None:
        user = get_current_user(_make_request("user-123"))
        assert isinstance(user, SimpleNamespace)
        assert user.id == "user-123"

    def test_raises_401_when_no_user_id(self) -> None:
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc:
            get_current_user(_make_request(user_id=None))
        assert exc.value.status_code == 401

    def test_id_is_string(self) -> None:
        assert isinstance(get_current_user(_make_request("abc")).id, str)


# ---------------------------------------------------------------------------
# CircuitBreaker
# Signature: CircuitBreaker(name, failure_threshold=5, recovery_timeout=30,
#                            success_threshold=2)
# ---------------------------------------------------------------------------


class TestCircuitBreaker:
    def test_initial_state_closed(self) -> None:
        cb = CircuitBreaker(name="test", failure_threshold=3, recovery_timeout=1)
        assert cb.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_opens_after_threshold_failures(self) -> None:
        cb = CircuitBreaker(name="test", failure_threshold=2, recovery_timeout=60)

        async def fail() -> None:
            raise ValueError("boom")

        for _ in range(2):
            with pytest.raises(ValueError):
                await cb.call(fail)

        assert cb.state == CircuitState.OPEN

    @pytest.mark.asyncio
    async def test_open_circuit_raises_circuit_open_error(self) -> None:
        cb = CircuitBreaker(name="test", failure_threshold=1, recovery_timeout=60)

        async def fail() -> None:
            raise RuntimeError("err")

        with pytest.raises(RuntimeError):
            await cb.call(fail)

        assert cb.state == CircuitState.OPEN
        with pytest.raises(CircuitOpenError):
            await cb.call(fail)

    @pytest.mark.asyncio
    async def test_success_keeps_closed(self) -> None:
        cb = CircuitBreaker(name="test", failure_threshold=3, recovery_timeout=1)

        async def ok() -> str:
            return "ok"

        assert await cb.call(ok) == "ok"
        assert cb.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_half_open_and_recovery(self) -> None:
        # recovery_timeout=0 so the circuit transitions to HALF_OPEN immediately
        cb = CircuitBreaker(
            name="test",
            failure_threshold=1,
            recovery_timeout=0,
            success_threshold=1,
        )

        async def fail() -> None:
            raise RuntimeError("err")

        with pytest.raises(RuntimeError):
            await cb.call(fail)

        assert cb.state == CircuitState.OPEN
        await asyncio.sleep(0.01)  # allow recovery_timeout=0 to expire

        async def ok() -> str:
            return "recovered"

        result = await cb.call(ok)
        assert result == "recovered"
        assert cb.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_failure_count_resets_on_success(self) -> None:
        cb = CircuitBreaker(name="test", failure_threshold=5, recovery_timeout=60)

        async def ok() -> None:
            pass

        # Force a few failures but not enough to open
        cb._failure_count = 3
        await cb.call(ok)
        assert cb._failure_count == 0


# ---------------------------------------------------------------------------
# RetryPolicy + retry_async + AsyncRetry
# Signature: RetryPolicy(max_attempts, base_delay, max_delay, exponential_base,
#                        retryable_exceptions)
# retry_async(func, *args, policy=policy, **kwargs)
# ---------------------------------------------------------------------------


class TestRetryPolicy:
    def test_delay_for_increases(self) -> None:
        p = RetryPolicy(max_attempts=5, base_delay=0.1, exponential_base=2.0)
        assert p.delay_for(2) > p.delay_for(1)

    def test_delay_capped_at_max_delay(self) -> None:
        p = RetryPolicy(max_attempts=5, base_delay=1.0, max_delay=2.0, exponential_base=10.0)
        assert p.delay_for(5) == 2.0

    @pytest.mark.asyncio
    async def test_retry_async_success_first_try(self) -> None:
        calls = 0

        async def op() -> str:
            nonlocal calls
            calls += 1
            return "done"

        result = await retry_async(op, policy=RetryPolicy(max_attempts=3, base_delay=0.0))
        assert result == "done"
        assert calls == 1

    @pytest.mark.asyncio
    async def test_retry_async_retries_on_transient(self) -> None:
        calls = 0

        async def op() -> str:
            nonlocal calls
            calls += 1
            if calls < 3:
                raise ConnectionError("transient")
            return "ok"

        result = await retry_async(op, policy=RetryPolicy(max_attempts=3, base_delay=0.0))
        assert result == "ok"
        assert calls == 3

    @pytest.mark.asyncio
    async def test_retry_async_exhausts_and_raises(self) -> None:
        async def always_fail() -> None:
            raise RuntimeError("permanent")

        with pytest.raises(RuntimeError, match="permanent"):
            await retry_async(
                always_fail,
                policy=RetryPolicy(max_attempts=2, base_delay=0.0),
            )

    @pytest.mark.asyncio
    async def test_async_retry_object(self) -> None:
        retrier = AsyncRetry(policy=RetryPolicy(max_attempts=3, base_delay=0.0))
        calls = 0

        async def op() -> str:
            nonlocal calls
            calls += 1
            if calls < 2:
                raise RuntimeError("boom")
            return "ok"

        result = await retrier(op)
        assert result == "ok"

    @pytest.mark.asyncio
    async def test_async_retry_run_alias(self) -> None:
        retrier = AsyncRetry(policy=RetryPolicy(max_attempts=2, base_delay=0.0))

        async def op() -> str:
            return "run"

        assert await retrier.run(op) == "run"


# ---------------------------------------------------------------------------
# RateLimiter
# Signature: RateLimiter(rate, capacity=None, *, burst=None)
# acquire() raises RateLimitExceeded when empty
# wait() blocks until tokens available
# ---------------------------------------------------------------------------


class TestRateLimiter:
    @pytest.mark.asyncio
    async def test_acquire_within_capacity_succeeds(self) -> None:
        rl = RateLimiter(rate=100.0, burst=10)
        for _ in range(5):
            await rl.acquire()  # should not raise

    @pytest.mark.asyncio
    async def test_acquire_over_capacity_raises(self) -> None:
        rl = RateLimiter(rate=1.0, burst=2)
        await rl.acquire()
        await rl.acquire()
        with pytest.raises(RateLimitExceeded):
            await rl.acquire()

    @pytest.mark.asyncio
    async def test_refills_over_time(self) -> None:
        rl = RateLimiter(rate=100.0, burst=1)  # 100 tokens/sec
        await rl.acquire()  # drain
        await asyncio.sleep(0.02)  # ~2 tokens refilled
        await rl.acquire()  # should succeed

    @pytest.mark.asyncio
    async def test_capacity_alias_works(self) -> None:
        rl = RateLimiter(rate=10.0, capacity=5)
        for _ in range(5):
            await rl.acquire()
        with pytest.raises(RateLimitExceeded):
            await rl.acquire()

    def test_invalid_rate_raises(self) -> None:
        with pytest.raises(ValueError):
            RateLimiter(rate=0, burst=1)

    def test_invalid_capacity_raises(self) -> None:
        with pytest.raises(ValueError):
            RateLimiter(rate=1.0)  # no capacity/burst

    @pytest.mark.asyncio
    async def test_wait_blocks_until_token_available(self) -> None:
        rl = RateLimiter(rate=200.0, burst=1)
        await rl.acquire()  # drain
        start = time.monotonic()
        await rl.wait()    # must block ~5ms for 1 token at 200/s
        assert time.monotonic() - start >= 0.004


# ---------------------------------------------------------------------------
# Bulkhead
# Signature: Bulkhead(max_concurrent, max_queue=0, *, name=None)
# Raises BulkheadFull when all slots (running + queued) are occupied
# ---------------------------------------------------------------------------


class TestBulkhead:
    @pytest.mark.asyncio
    async def test_normal_concurrent_access(self) -> None:
        bh = Bulkhead(max_concurrent=2)
        async with bh:
            async with bh:
                pass  # 2 concurrent — should not raise

    @pytest.mark.asyncio
    async def test_slot_released_after_exit(self) -> None:
        bh = Bulkhead(max_concurrent=1)
        async with bh:
            pass
        async with bh:  # slot freed — must succeed
            pass

    @pytest.mark.asyncio
    async def test_rejects_over_capacity(self) -> None:
        bh = Bulkhead(max_concurrent=1, max_queue=0)
        # Drain the queue_semaphore to simulate full capacity
        bh._queue_semaphore._value = 0  # type: ignore[attr-defined]
        with pytest.raises(BulkheadFull):
            async with bh:
                pass

    @pytest.mark.asyncio
    async def test_acquire_context_manager(self) -> None:
        bh = Bulkhead(max_concurrent=2, name="test")
        async with bh.acquire():
            pass  # should not raise

    def test_invalid_max_concurrent_raises(self) -> None:
        with pytest.raises(ValueError):
            Bulkhead(max_concurrent=0)


# ---------------------------------------------------------------------------
# with_timeout
# Signature: with_timeout(func, *args, timeout=..., **kwargs)
# func must be a CALLABLE, not a coroutine object
# ---------------------------------------------------------------------------


class TestTimeout:
    @pytest.mark.asyncio
    async def test_fast_function_completes(self) -> None:
        async def fast() -> str:
            return "done"

        result = await with_timeout(fast, timeout=5.0)
        assert result == "done"

    @pytest.mark.asyncio
    async def test_slow_function_raises_timeout(self) -> None:
        from rigpa_lms.core.resilience.timeout import TimeoutError as RigpaTimeout

        async def slow() -> None:
            await asyncio.sleep(10)

        with pytest.raises(RigpaTimeout):
            await with_timeout(slow, timeout=0.05)

    @pytest.mark.asyncio
    async def test_args_forwarded(self) -> None:
        async def add(a: int, b: int) -> int:
            return a + b

        result = await with_timeout(add, 3, 4, timeout=5.0)
        assert result == 7


# ---------------------------------------------------------------------------
# Resilience decorators
# Actual names: @circuit_breaker(cb), @retry(...), @timeout(s),
#               @rate_limit(rate, burst), @bulkhead(name, ...)
# ---------------------------------------------------------------------------


class TestResilienceDecorators:
    @pytest.mark.asyncio
    async def test_retry_decorator_retries_on_transient(self) -> None:
        from rigpa_lms.core.resilience.decorators import retry

        calls = 0

        @retry(max_attempts=3, base_delay=0.0)
        async def op() -> str:
            nonlocal calls
            calls += 1
            if calls < 2:
                raise RuntimeError("transient")
            return "ok"

        assert await op() == "ok"
        assert calls == 2

    @pytest.mark.asyncio
    async def test_circuit_breaker_decorator_passes_through(self) -> None:
        from rigpa_lms.core.resilience.decorators import circuit_breaker

        cb = CircuitBreaker(name="test-dec", failure_threshold=5, recovery_timeout=60)

        @circuit_breaker(cb)
        async def reliable() -> str:
            return "result"

        assert await reliable() == "result"

    @pytest.mark.asyncio
    async def test_timeout_decorator(self) -> None:
        from rigpa_lms.core.resilience.decorators import timeout

        @timeout(seconds=5.0)
        async def fast() -> str:
            return "quick"

        assert await fast() == "quick"

    @pytest.mark.asyncio
    async def test_bulkhead_decorator(self) -> None:
        from rigpa_lms.core.resilience.decorators import bulkhead

        @bulkhead(name="test", max_concurrent=2)
        async def work() -> str:
            return "done"

        assert await work() == "done"

    @pytest.mark.asyncio
    async def test_rate_limit_decorator(self) -> None:
        from rigpa_lms.core.resilience.decorators import rate_limit

        @rate_limit(rate=100.0, burst=10)
        async def fast_endpoint() -> str:
            return "ok"

        assert await fast_endpoint() == "ok"
