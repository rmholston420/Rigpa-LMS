"""
rigpa.core.resilience.circuit_breaker — Three-state async circuit breaker.

States
------
CLOSED     Normal operation. Failures are counted.
OPEN       Failure threshold exceeded. All calls raise CircuitBreakerOpen.
HALF_OPEN  Recovery timeout elapsed. One probe call is allowed through.
           Success → CLOSED; failure → OPEN (reset timer).
"""

from __future__ import annotations

import asyncio
import inspect
import time
from enum import Enum
from typing import Any, Awaitable, Callable, Coroutine, Union

import structlog

log = structlog.get_logger(__name__)


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreakerOpen(Exception):
    """Raised when a call is attempted on an OPEN circuit breaker."""

    def __init__(self, name: str, retry_after: float) -> None:
        self.name = name
        self.retry_after = retry_after
        super().__init__(f"Circuit '{name}' is OPEN. Retry after {retry_after:.1f}s.")


CircuitBreakerOpenError = CircuitBreakerOpen


class CircuitBreaker:
    """
    Async circuit breaker.

    Accepts both callables and already-created coroutines in .call()::

        await cb.call(my_fn, arg1)   # callable
        await cb.call(my_fn(arg1))   # coroutine

    Args:
        name:             Identifier used in log messages.
        threshold:        Number of consecutive failures before opening.
        recovery_timeout: Seconds to wait before moving to HALF_OPEN.
    """

    def __init__(
        self,
        name: str = "default",
        threshold: int = 5,
        recovery_timeout: float = 30.0,
    ) -> None:
        self.name = name
        self.threshold = threshold
        self.recovery_timeout = recovery_timeout

        self._state: CircuitState = CircuitState.CLOSED
        self._failure_count: int = 0
        self._opened_at: float | None = None
        self._lock = asyncio.Lock()

    @property
    def state(self) -> CircuitState:
        return self._state

    def _retry_after(self) -> float:
        if self._opened_at is None:
            return 0.0
        elapsed = time.monotonic() - self._opened_at
        return max(0.0, self.recovery_timeout - elapsed)

    async def _transition(self, new_state: CircuitState) -> None:
        old = self._state
        self._state = new_state
        log.info(
            "circuit_breaker_state_change",
            name=self.name,
            old=old.value,
            new=new_state.value,
        )

    async def call(
        self,
        fn: Union[Callable[..., Awaitable[Any]], Coroutine[Any, Any, Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """
        Execute *fn* through the circuit breaker.

        Accepts a callable (``fn(*args, **kwargs)``) or a bare coroutine object.

        Raises:
            CircuitBreakerOpen: When the circuit is OPEN.
            Any exception raised by *fn*.
        """
        async with self._lock:
            if self._state == CircuitState.OPEN:
                retry_after = self._retry_after()
                if retry_after > 0:
                    raise CircuitBreakerOpen(self.name, retry_after)
                await self._transition(CircuitState.HALF_OPEN)

        # Build the awaitable
        if inspect.iscoroutine(fn):
            coro: Awaitable[Any] = fn  # type: ignore[assignment]
        else:
            coro = fn(*args, **kwargs)  # type: ignore[operator]

        try:
            result = await coro
        except Exception as exc:
            async with self._lock:
                self._failure_count += 1
                if self._state == CircuitState.HALF_OPEN:
                    self._opened_at = time.monotonic()
                    await self._transition(CircuitState.OPEN)
                elif self._failure_count >= self.threshold:
                    self._opened_at = time.monotonic()
                    await self._transition(CircuitState.OPEN)
                log.warning(
                    "circuit_breaker_failure",
                    name=self.name,
                    failures=self._failure_count,
                    error=str(exc),
                )
            raise

        async with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                await self._transition(CircuitState.CLOSED)
            self._failure_count = 0

        return result

    def reset(self) -> None:
        """Manually reset to CLOSED state (useful in tests)."""
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._opened_at = None
