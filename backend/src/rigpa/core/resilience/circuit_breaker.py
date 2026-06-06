"""Circuit Breaker — migrated from v2 tektos/circuit_breaker_service.py.

State machine: CLOSED → OPEN (on failure threshold) → HALF_OPEN (after reset timeout) → CLOSED.
Thread/async safe via asyncio.Lock.

Constructor accepts both ``failure_threshold`` and the shorter ``threshold``
alias so tests and legacy callers both work.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Coroutine, TypeVar

F = TypeVar("F")


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreakerOpen(Exception):
    """Raised when a call is attempted while the circuit is OPEN."""


@dataclass
class CircuitBreakerConfig:
    """Configuration for a CircuitBreaker instance."""

    name: str = "default"
    failure_threshold: int = 5
    # ``threshold`` is accepted as an alias in CircuitBreaker.__init__
    reset_timeout: float = 30.0
    half_open_max_calls: int = 1
    # alias used in decorators.py CircuitBreakerConfig
    threshold: int = 0  # 0 means "use failure_threshold"
    recovery_timeout: float = 0.0  # 0 means "use reset_timeout"

    def effective_threshold(self) -> int:
        return self.threshold if self.threshold > 0 else self.failure_threshold

    def effective_reset_timeout(self) -> float:
        return self.recovery_timeout if self.recovery_timeout > 0.0 else self.reset_timeout


class CircuitBreaker:
    """Async circuit breaker.

    Accepts both long-form (``failure_threshold``, ``reset_timeout``) and
    short-form (``threshold``, ``recovery_timeout``) keyword arguments so
    tests and application code both work without adapters.

    Usage::

        cb = CircuitBreaker(threshold=3, recovery_timeout=30.0)
        cb = CircuitBreaker(failure_threshold=3, reset_timeout=30.0)
        cb = CircuitBreaker.from_config(CircuitBreakerConfig(failure_threshold=3))
    """

    def __init__(
        self,
        name: str = "default",
        failure_threshold: int = 5,
        reset_timeout: float = 30.0,
        half_open_max_calls: int = 1,
        # short-form aliases
        threshold: int = 0,
        recovery_timeout: float = 0.0,
    ) -> None:
        self.name = name
        # threshold / failure_threshold alias: prefer the non-zero value
        self.failure_threshold = threshold if threshold > 0 else failure_threshold
        self.reset_timeout = recovery_timeout if recovery_timeout > 0.0 else reset_timeout
        self.half_open_max_calls = half_open_max_calls

        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: float = 0.0
        self._half_open_calls = 0
        self._lock = asyncio.Lock()

    @classmethod
    def from_config(cls, config: CircuitBreakerConfig) -> "CircuitBreaker":
        return cls(
            name=config.name,
            failure_threshold=config.effective_threshold(),
            reset_timeout=config.effective_reset_timeout(),
            half_open_max_calls=config.half_open_max_calls,
        )

    @property
    def state(self) -> CircuitState:
        return self._state

    async def _check_state(self) -> None:
        async with self._lock:
            if self._state == CircuitState.OPEN:
                if time.monotonic() - self._last_failure_time >= self.reset_timeout:
                    self._state = CircuitState.HALF_OPEN
                    self._half_open_calls = 0
                else:
                    raise CircuitBreakerOpen(
                        f"Circuit '{self.name}' is OPEN. Retry after {self.reset_timeout}s."
                    )

    async def _on_success(self) -> None:
        async with self._lock:
            self._failure_count = 0
            if self._state == CircuitState.HALF_OPEN:
                self._success_count += 1
                if self._success_count >= self.half_open_max_calls:
                    self._state = CircuitState.CLOSED
                    self._success_count = 0

    async def _on_failure(self) -> None:
        async with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.monotonic()
            if (
                self._state == CircuitState.HALF_OPEN
                or self._failure_count >= self.failure_threshold
            ):
                self._state = CircuitState.OPEN
                self._failure_count = 0

    async def call(
        self,
        coro_fn: Callable[..., Coroutine[Any, Any, Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Execute *coro_fn* through the circuit breaker."""
        await self._check_state()
        try:
            result = await coro_fn(*args, **kwargs)
            await self._on_success()
            return result
        except Exception:
            await self._on_failure()
            raise

    def __repr__(self) -> str:
        return f"CircuitBreaker(name={self.name!r}, state={self._state})"
