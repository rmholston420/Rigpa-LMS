"""rigpa.core.resilience.circuit_breaker — CLOSED → OPEN → HALF_OPEN state machine."""
from __future__ import annotations

import asyncio
import time
from enum import Enum, auto
from typing import Any, Callable, Awaitable


class CircuitState(Enum):
    CLOSED = auto()
    OPEN = auto()
    HALF_OPEN = auto()


class CircuitBreakerOpen(Exception):
    """Raised when the circuit is OPEN and calls are being rejected."""


class CircuitBreaker:
    def __init__(
        self,
        threshold: int = 5,
        recovery_timeout: float = 30.0,
        name: str = "unnamed",
    ) -> None:
        self.threshold = threshold
        self.recovery_timeout = recovery_timeout
        self.name = name
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._opened_at: float | None = None
        self._lock = asyncio.Lock()

    @property
    def state(self) -> CircuitState:
        return self._state

    async def call(self, fn: Callable[..., Awaitable[Any]], *args: Any, **kwargs: Any) -> Any:
        async with self._lock:
            if self._state == CircuitState.OPEN:
                elapsed = time.monotonic() - (self._opened_at or 0)
                if elapsed >= self.recovery_timeout:
                    self._state = CircuitState.HALF_OPEN
                else:
                    raise CircuitBreakerOpen(
                        f"Circuit '{self.name}' OPEN. Retry in "
                        f"{self.recovery_timeout - elapsed:.1f}s."
                    )
        try:
            result = await fn(*args, **kwargs)
            async with self._lock:
                self._failure_count = 0
                self._state = CircuitState.CLOSED
            return result
        except Exception:
            async with self._lock:
                self._failure_count += 1
                if (
                    self._failure_count >= self.threshold
                    or self._state == CircuitState.HALF_OPEN
                ):
                    self._state = CircuitState.OPEN
                    self._opened_at = time.monotonic()
            raise

    def reset(self) -> None:
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._opened_at = None
