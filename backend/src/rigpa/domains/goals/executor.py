"""Goal executor — migrated from v2 tektos/executor.py.

Responsible for running goal pipelines asynchronously.
All imports use rigpa.domains.goals namespace (v2 tektos.* removed).
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Coroutine, Optional

from rigpa.core.config import settings
from rigpa.core.resilience import (
    CircuitBreaker,
    RetryPolicy,
    retry,
    timeout,
)

logger = logging.getLogger(__name__)


class ExecutionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class ExecutionContext:
    """Runtime context for a single goal execution."""

    execution_id: uuid.UUID = field(default_factory=uuid.uuid4)
    goal_id: Optional[uuid.UUID] = None
    parameters: dict[str, Any] = field(default_factory=dict)
    status: ExecutionStatus = ExecutionStatus.PENDING
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)


class GoalExecutor:
    """Executes goal pipelines with resilience wrapping.

    Integrates circuit breaker, retry, and timeout from core.resilience.
    This is the canonical executor — replaces all tektos.executor references.
    """

    def __init__(
        self,
        circuit_breaker: Optional[CircuitBreaker] = None,
        retry_policy: Optional[RetryPolicy] = None,
        execution_timeout: float = 60.0,
    ) -> None:
        self._cb = circuit_breaker or CircuitBreaker(
            name="goal_executor",
            failure_threshold=5,
            reset_timeout=30.0,
        )
        self._retry_policy = retry_policy or RetryPolicy(max_attempts=3, base_delay=1.0)
        self._timeout_secs = execution_timeout
        self._active: dict[uuid.UUID, asyncio.Task[Any]] = {}

    async def execute(
        self,
        handler: Callable[[ExecutionContext], Coroutine[Any, Any, dict[str, Any]]],
        context: ExecutionContext,
    ) -> ExecutionContext:
        """Run *handler* with the given *context* under resilience wrappers."""
        context.status = ExecutionStatus.RUNNING
        logger.info(
            "Executing goal %s (exec_id=%s)", context.goal_id, context.execution_id
        )

        # Build a one-shot wrapped coroutine using decorator factories.
        # timeout wraps retry wraps circuit-breaker call.
        @retry(self._retry_policy)
        @timeout(self._timeout_secs)
        async def _run() -> dict[str, Any]:
            return await self._cb.call(handler, context)

        task = asyncio.ensure_future(_run())
        self._active[context.execution_id] = task
        try:
            context.result = await task
            context.status = ExecutionStatus.COMPLETED
        except asyncio.CancelledError:
            context.status = ExecutionStatus.CANCELLED
            context.error = "Execution cancelled"
        except Exception as exc:  # noqa: BLE001
            context.status = ExecutionStatus.FAILED
            context.error = str(exc)
            logger.exception("Goal execution failed: %s", exc)
        finally:
            self._active.pop(context.execution_id, None)

        return context

    async def cancel(self, execution_id: uuid.UUID) -> bool:
        """Cancel an in-progress execution. Returns True if found."""
        task = self._active.get(execution_id)
        if task and not task.done():
            task.cancel()
            return True
        return False

    @property
    def active_executions(self) -> list[uuid.UUID]:
        return list(self._active.keys())


# Module-level singleton — use this in routers and services.
_default_executor: Optional[GoalExecutor] = None


def get_executor() -> GoalExecutor:
    """FastAPI dependency: returns the module-level GoalExecutor singleton."""
    global _default_executor
    if _default_executor is None:
        _default_executor = GoalExecutor()
    return _default_executor
