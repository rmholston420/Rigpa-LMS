"""Goals executor (migrated from the legacy Forge-precursor executor).

Provides the async task execution contract used by the simulation
and goal-processing pipelines.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Execution status enum
# ---------------------------------------------------------------------------

class ExecutionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


# ---------------------------------------------------------------------------
# Data containers
# ---------------------------------------------------------------------------

@dataclass
class ExecutionContext:
    """Carries task identity and payload into an executor.

    Parameters
    ----------
    task_id:
        Unique identifier for this execution unit.
    payload:
        Arbitrary data consumed by the executor.
    metadata:
        Optional key/value bag for tracing, config overrides, etc.
    started_at:
        UTC timestamp of when this context was created.
    """
    task_id: str
    payload: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class ExecutionResult:
    task_id: str
    success: bool
    output: Any
    error: str | None = None
    duration_ms: float = 0.0
    status: ExecutionStatus = ExecutionStatus.COMPLETED
    completed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# Abstract base executor
# ---------------------------------------------------------------------------

class BaseExecutor(ABC):
    """Abstract base for all domain executors."""

    name: str = "base"
    timeout_seconds: float = 30.0

    def _retry_policy(self) -> Any:
        """Return a default RetryPolicy (imported lazily to avoid circular imports)."""
        from rigpa.core.resilience import RetryPolicy
        return RetryPolicy(max_attempts=1, base_delay=0.0)  # default: no retry

    @abstractmethod
    async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
        """Perform the actual work. Must be overridden."""
        ...

    async def run(self, ctx: ExecutionContext) -> ExecutionResult:
        """Execute with retry + timeout wrapping."""
        import time
        from rigpa.core.resilience import retry_async, with_timeout

        policy = self._retry_policy()
        t0 = time.monotonic()
        try:
            result = await with_timeout(
                retry_async,
                self.execute,
                ctx,
                policy=policy,
                timeout=self.timeout_seconds,
            )
        except Exception as exc:
            duration = (time.monotonic() - t0) * 1000
            logger.exception("Executor '%s' failed for task %s", self.name, ctx.task_id)
            return ExecutionResult(
                task_id=ctx.task_id,
                success=False,
                output=None,
                error=str(exc),
                duration_ms=duration,
                status=ExecutionStatus.FAILED,
            )
        duration = (time.monotonic() - t0) * 1000
        result.duration_ms = duration
        return result


# ---------------------------------------------------------------------------
# Built-in executors
# ---------------------------------------------------------------------------

class NoOpExecutor(BaseExecutor):
    """Pass-through executor used in tests and as a placeholder."""

    name = "noop"

    async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
        return ExecutionResult(
            task_id=ctx.task_id,
            success=True,
            output={"noop": True, "payload": ctx.payload},
            status=ExecutionStatus.COMPLETED,
        )


class GoalExecutor(BaseExecutor):
    """Executor for goal-domain tasks."""

    name = "goal"

    async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
        logger.debug("GoalExecutor executing task %s", ctx.task_id)
        return ExecutionResult(
            task_id=ctx.task_id,
            success=True,
            output={"goal_result": ctx.payload},
            status=ExecutionStatus.COMPLETED,
        )


# ---------------------------------------------------------------------------
# Registry & factory
# ---------------------------------------------------------------------------

_EXECUTOR_REGISTRY: dict[str, type[BaseExecutor]] = {
    "noop": NoOpExecutor,
    "goal": GoalExecutor,
}


def register_executor(name: str, cls: type[BaseExecutor]) -> None:
    _EXECUTOR_REGISTRY[name] = cls


def get_executor(name: str = "goal") -> BaseExecutor:
    cls = _EXECUTOR_REGISTRY.get(name)
    if cls is None:
        raise KeyError(
            f"Unknown executor: {name!r}. "
            f"Registered: {list(_EXECUTOR_REGISTRY)}"
        )
    return cls()


__all__ = [
    "ExecutionContext",
    "ExecutionResult",
    "ExecutionStatus",
    "BaseExecutor",
    "NoOpExecutor",
    "GoalExecutor",
    "get_executor",
    "register_executor",
]
