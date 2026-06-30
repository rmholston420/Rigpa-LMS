"""Circuit breaker (migrated from the legacy Forge-precursor circuit_breaker_service.py).

Three-state FSM: CLOSED → OPEN → HALF_OPEN → CLOSED.
All state mutations are protected by asyncio.Lock to be concurrency-safe.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from enum import Enum
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

F = TypeVar("F")


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(RuntimeError):
    """Raised when a call is attempted while the circuit is OPEN."""


class CircuitBreaker:
    """Async-safe circuit breaker.

    Parameters
    ----------
    name:
        Human-readable label used in log messages.
    failure_threshold:
        Consecutive failures required to trip the circuit.
    recovery_timeout:
        Seconds to wait in OPEN state before transitioning to HALF_OPEN.
    success_threshold:
        Consecutive successes required in HALF_OPEN to close the circuit.
    """

    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        success_threshold: int = 2,
    ) -> None:
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.success_threshold = success_threshold

        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: float = 0.0
        self._lock = asyncio.Lock()

    @property
    def state(self) -> CircuitState:
        return self._state

    async def call(
        self,
        func: Callable[..., Awaitable[Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Execute *func* through the circuit breaker."""
        async with self._lock:
            await self._maybe_transition()
            if self._state is CircuitState.OPEN:
                raise CircuitOpenError(
                    f"Circuit '{self.name}' is OPEN — request rejected"
                )

        try:
            result = await func(*args, **kwargs)
        except Exception:
            async with self._lock:
                self._on_failure()
            raise
        else:
            async with self._lock:
                self._on_success()
            return result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _maybe_transition(self) -> None:
        """Check whether OPEN → HALF_OPEN transition is due."""
        if (
            self._state is CircuitState.OPEN
            and (time.monotonic() - self._last_failure_time) >= self.recovery_timeout
        ):
            self._state = CircuitState.HALF_OPEN
            self._success_count = 0
            logger.info("CircuitBreaker '%s' → HALF_OPEN", self.name)

    def _on_failure(self) -> None:
        self._last_failure_time = time.monotonic()
        if self._state is CircuitState.HALF_OPEN:
            self._state = CircuitState.OPEN
            logger.warning("CircuitBreaker '%s' → OPEN (probe failed)", self.name)
            return
        self._failure_count += 1
        if self._failure_count >= self.failure_threshold:
            self._state = CircuitState.OPEN
            logger.warning(
                "CircuitBreaker '%s' → OPEN (%d failures)",
                self.name,
                self._failure_count,
            )

    def _on_success(self) -> None:
        if self._state is CircuitState.HALF_OPEN:
            self._success_count += 1
            if self._success_count >= self.success_threshold:
                self._state = CircuitState.CLOSED
                self._failure_count = 0
                logger.info("CircuitBreaker '%s' → CLOSED", self.name)
        else:
            self._failure_count = 0
