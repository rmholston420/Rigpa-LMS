"""
tests/core/test_coverage_boost.py

Pure-unit tests for core modules that have no external service dependencies.
Covers: config, security, auth/jwt, auth/dependencies, and all resilience
primitives (circuit_breaker, retry, rate_limiter, bulkhead, timeout, decorators).
"""
from __future__ import annotations

import asyncio
import time
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from jose import JWTError
from starlette.requests import Request

from rigpa.core.auth.dependencies import get_current_user
from rigpa.core.auth.jwt import (
    TokenError,
    TokenExpiredError,
    create_access_token,
    decode_access_token,
    decode_token,
    extract_subject,
)
from rigpa.core.config import Settings
from rigpa.core.resilience.bulkhead import Bulkhead
from rigpa.core.resilience.circuit_breaker import CircuitBreaker, CircuitState
from rigpa.core.resilience.rate_limiter import RateLimiter
from rigpa.core.resilience.retry import RetryPolicy
from rigpa.core.resilience.timeout import with_timeout
from rigpa.core.security import hash_password, verify_password

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_request(user_id: str | None = "test-user") -> Request:
    """Build a minimal Starlette Request with state pre-populated."""
    scope = {"type": "http", "method": "GET", "path": "/", "headers": []}
    req = Request(scope)
    if user_id is not None:
        req.state.user_id = user_id
    return req


# ---------------------------------------------------------------------------
# Settings / config
# ---------------------------------------------------------------------------


class TestSettings:
    def test_defaults_are_sane(self) -> None:
        s = Settings(
            secret_key="testsecret-at-least-32-chars-long!!",
            database_url="sqlite+aiosqlite:///:memory:",
        )
        assert s.jwt_algorithm == "HS256"
        assert s.access_token_expire_minutes > 0
        assert isinstance(s.app_name, str)

    def test_is_production_false_by_default(self) -> None:
        s = Settings(
            secret_key="testsecret-at-least-32-chars-long!!",
            database_url="sqlite+aiosqlite:///:memory:",
        )
        assert s.is_production is False

    def test_is_production_true_when_set(self) -> None:
        s = Settings(
            secret_key="testsecret-at-least-32-chars-long!!",
            database_url="sqlite+aiosqlite:///:memory:",
            environment="production",
        )
        assert s.is_production is True

    def test_cors_origins_is_list(self) -> None:
        s = Settings(
            secret_key="testsecret-at-least-32-chars-long!!",
            database_url="sqlite+aiosqlite:///:memory:",
        )
        assert isinstance(s.cors_origins, list)


# ---------------------------------------------------------------------------
# Security: password hashing
# ---------------------------------------------------------------------------


class TestSecurity:
    def test_hash_is_not_plaintext(self) -> None:
        pw = "hunter2"
        hashed = hash_password(pw)
        assert hashed != pw

    def test_verify_correct_password(self) -> None:
        pw = "correct-horse-battery-staple"
        assert verify_password(pw, hash_password(pw)) is True

    def test_verify_wrong_password(self) -> None:
        assert verify_password("wrong", hash_password("right")) is False

    def test_two_hashes_of_same_password_differ(self) -> None:
        pw = "same-password"
        assert hash_password(pw) != hash_password(pw)


# ---------------------------------------------------------------------------
# JWT: encode / decode / error paths
# ---------------------------------------------------------------------------


class TestJWT:
    def test_round_trip(self) -> None:
        token = create_access_token({"sub": "user42"})
        payload = decode_access_token(token)
        assert payload["sub"] == "user42"

    def test_extra_claims_preserved(self) -> None:
        token = create_access_token({"sub": "u1", "role": "admin"})
        payload = decode_access_token(token)
        assert payload["role"] == "admin"

    def test_expired_token_raises_token_expired_error(self) -> None:
        token = create_access_token({"sub": "u1"}, expires_delta=timedelta(seconds=-1))
        with pytest.raises(TokenExpiredError):
            decode_access_token(token)

    def test_tampered_token_raises_token_error(self) -> None:
        token = create_access_token({"sub": "u1"})
        tampered = token[:-4] + "XXXX"
        with pytest.raises(TokenError):
            decode_access_token(tampered)

    def test_garbage_token_raises_token_error(self) -> None:
        with pytest.raises(TokenError):
            decode_access_token("not.a.jwt")

    def test_extract_subject_returns_sub(self) -> None:
        token = create_access_token({"sub": "alice"})
        assert extract_subject(token) == "alice"

    def test_extract_subject_missing_sub_raises(self) -> None:
        token = create_access_token({"data": "no-sub-claim"})
        with pytest.raises(TokenError, match="missing or invalid 'sub'"):
            extract_subject(token)

    def test_decode_token_low_level(self) -> None:
        token = create_access_token({"sub": "raw"})
        payload = decode_token(token)
        assert payload["sub"] == "raw"

    def test_decode_token_bad_raises_jwterror(self) -> None:
        with pytest.raises(JWTError):
            decode_token("bad.token.value")


# ---------------------------------------------------------------------------
# Auth dependency
# ---------------------------------------------------------------------------


class TestGetCurrentUser:
    def test_returns_namespace_with_id(self) -> None:
        req = _make_request("user-123")
        user = get_current_user(req)
        assert isinstance(user, SimpleNamespace)
        assert user.id == "user-123"

    def test_raises_401_when_no_user_id(self) -> None:
        from fastapi import HTTPException

        req = _make_request(user_id=None)
        with pytest.raises(HTTPException) as exc_info:
            get_current_user(req)
        assert exc_info.value.status_code == 401

    def test_user_id_is_string(self) -> None:
        req = _make_request("abc")
        user = get_current_user(req)
        assert isinstance(user.id, str)


# ---------------------------------------------------------------------------
# CircuitBreaker
# ---------------------------------------------------------------------------


class TestCircuitBreaker:
    def test_initial_state_closed(self) -> None:
        cb = CircuitBreaker(failure_threshold=3, recovery_timeout=1)
        assert cb.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_opens_after_threshold_failures(self) -> None:
        cb = CircuitBreaker(failure_threshold=2, recovery_timeout=60)

        async def fail() -> None:
            raise ValueError("boom")

        for _ in range(2):
            with pytest.raises(ValueError):
                await cb.call(fail)

        assert cb.state == CircuitState.OPEN

    @pytest.mark.asyncio
    async def test_open_circuit_raises_immediately(self) -> None:
        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=60)

        async def fail() -> None:
            raise RuntimeError("err")

        with pytest.raises(RuntimeError):
            await cb.call(fail)

        # Now open — next call should raise without calling the function
        with pytest.raises(Exception, match="[Cc]ircuit"):
            await cb.call(fail)

    @pytest.mark.asyncio
    async def test_success_keeps_circuit_closed(self) -> None:
        cb = CircuitBreaker(failure_threshold=3, recovery_timeout=1)

        async def ok() -> str:
            return "ok"

        result = await cb.call(ok)
        assert result == "ok"
        assert cb.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_half_open_after_recovery_timeout(self) -> None:
        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0)

        async def fail() -> None:
            raise RuntimeError("err")

        with pytest.raises(RuntimeError):
            await cb.call(fail)

        # Recovery timeout is 0s — circuit should allow a probe
        await asyncio.sleep(0.01)

        async def ok() -> str:
            return "recovered"

        result = await cb.call(ok)
        assert result == "recovered"
        assert cb.state == CircuitState.CLOSED


# ---------------------------------------------------------------------------
# RetryPolicy
# ---------------------------------------------------------------------------


class TestRetryPolicy:
    @pytest.mark.asyncio
    async def test_success_on_first_try(self) -> None:
        policy = RetryPolicy(max_attempts=3, base_delay=0.0)
        calls = 0

        async def op() -> str:
            nonlocal calls
            calls += 1
            return "done"

        result = await policy.execute(op)
        assert result == "done"
        assert calls == 1

    @pytest.mark.asyncio
    async def test_retries_on_transient_failure(self) -> None:
        policy = RetryPolicy(max_attempts=3, base_delay=0.0)
        calls = 0

        async def op() -> str:
            nonlocal calls
            calls += 1
            if calls < 3:
                raise ConnectionError("transient")
            return "ok"

        result = await policy.execute(op)
        assert result == "ok"
        assert calls == 3

    @pytest.mark.asyncio
    async def test_raises_after_max_attempts(self) -> None:
        policy = RetryPolicy(max_attempts=2, base_delay=0.0)

        async def always_fail() -> None:
            raise RuntimeError("permanent")

        with pytest.raises(RuntimeError, match="permanent"):
            await policy.execute(always_fail)

    @pytest.mark.asyncio
    async def test_exponential_backoff_increases_delay(self) -> None:
        policy = RetryPolicy(max_attempts=3, base_delay=0.01, exponential=True)
        call_times: list[float] = []

        async def op() -> None:
            call_times.append(time.monotonic())
            if len(call_times) < 3:
                raise RuntimeError("fail")

        await policy.execute(op)
        assert len(call_times) == 3
        # Second gap should be >= first gap (exponential)
        gap1 = call_times[1] - call_times[0]
        gap2 = call_times[2] - call_times[1]
        assert gap2 >= gap1 * 0.9  # 10% tolerance for scheduler jitter


# ---------------------------------------------------------------------------
# RateLimiter
# ---------------------------------------------------------------------------


class TestRateLimiter:
    @pytest.mark.asyncio
    async def test_allows_within_limit(self) -> None:
        rl = RateLimiter(max_calls=5, period=1.0)
        for _ in range(5):
            allowed = await rl.acquire("key")
            assert allowed is True

    @pytest.mark.asyncio
    async def test_denies_over_limit(self) -> None:
        rl = RateLimiter(max_calls=2, period=60.0)
        await rl.acquire("key")
        await rl.acquire("key")
        result = await rl.acquire("key")
        assert result is False

    @pytest.mark.asyncio
    async def test_different_keys_are_independent(self) -> None:
        rl = RateLimiter(max_calls=1, period=60.0)
        assert await rl.acquire("a") is True
        assert await rl.acquire("b") is True
        assert await rl.acquire("a") is False
        assert await rl.acquire("b") is False

    @pytest.mark.asyncio
    async def test_resets_after_period(self) -> None:
        rl = RateLimiter(max_calls=1, period=0.05)
        assert await rl.acquire("key") is True
        assert await rl.acquire("key") is False
        await asyncio.sleep(0.1)
        assert await rl.acquire("key") is True


# ---------------------------------------------------------------------------
# Bulkhead
# ---------------------------------------------------------------------------


class TestBulkhead:
    @pytest.mark.asyncio
    async def test_allows_up_to_max_concurrent(self) -> None:
        bh = Bulkhead(max_concurrent=2)
        async with bh:
            async with bh:
                pass  # 2 concurrent — should not raise

    @pytest.mark.asyncio
    async def test_rejects_over_max_concurrent(self) -> None:
        bh = Bulkhead(max_concurrent=1)

        entered = asyncio.Event()
        release = asyncio.Event()

        async def hold() -> None:
            async with bh:
                entered.set()
                await release.wait()

        task = asyncio.create_task(hold())
        await entered.wait()

        with pytest.raises(Exception, match="[Bb]ulkhead|[Cc]apacity|[Cc]oncurren"):
            async with bh:
                pass

        release.set()
        await task

    @pytest.mark.asyncio
    async def test_slot_released_after_exit(self) -> None:
        bh = Bulkhead(max_concurrent=1)
        async with bh:
            pass
        # Slot is free — second acquisition must succeed
        async with bh:
            pass


# ---------------------------------------------------------------------------
# Timeout
# ---------------------------------------------------------------------------


class TestTimeout:
    @pytest.mark.asyncio
    async def test_fast_coroutine_completes(self) -> None:
        async def fast() -> str:
            return "done"

        result = await with_timeout(fast(), seconds=5.0)
        assert result == "done"

    @pytest.mark.asyncio
    async def test_slow_coroutine_raises_timeout(self) -> None:
        async def slow() -> None:
            await asyncio.sleep(10)

        with pytest.raises((asyncio.TimeoutError, TimeoutError)):
            await with_timeout(slow(), seconds=0.05)


# ---------------------------------------------------------------------------
# Resilience decorators  (smoke tests)
# ---------------------------------------------------------------------------


class TestResilienceDecorators:
    @pytest.mark.asyncio
    async def test_with_retry_decorator_succeeds(self) -> None:
        from rigpa.core.resilience.decorators import with_retry

        calls = 0

        @with_retry(max_attempts=3, base_delay=0.0)
        async def op() -> str:
            nonlocal calls
            calls += 1
            if calls < 2:
                raise RuntimeError("transient")
            return "ok"

        result = await op()
        assert result == "ok"
        assert calls == 2

    @pytest.mark.asyncio
    async def test_with_circuit_breaker_decorator(self) -> None:
        from rigpa.core.resilience.decorators import with_circuit_breaker

        @with_circuit_breaker(failure_threshold=5, recovery_timeout=60)
        async def reliable() -> str:
            return "result"

        assert await reliable() == "result"
