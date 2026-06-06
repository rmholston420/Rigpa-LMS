"""Goals executor — migrated from tektos/executor.py.

Provides the async task execution contract used by the simulation
and goal-processing pipelines.
"""
from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from rigpa.core.resilience import RetryPolicy, retry_async, with_timeout

logger = logging.getLogger(__name__)


@dataclass
class ExecutionContext:
    task_id: str
    payload: dict[str, Any]
    metadata: dict[str, Any] = field(default_factory=dict)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class ExecutionResult:
    task_id: str
    success: bool
    output: Any
    error: str | None = None
    duration_ms: float = 0.0
    completed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class BaseExecutor(ABC):
    """Abstract base for all domain executors."""

    name: str = "base"
    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)  # type: ignore[assignment]
    timeout_seconds: float = 30.0

    @abstractmethod
    async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
        """Perform the actual work.  Must be overridden."""
        ...

    async def run(self, ctx: ExecutionContext) -> ExecutionResult:
        """Execute with retry + timeout wrapping."""
        import time

        t0 = time.monotonic()
        try:
            result = await with_timeout(
                retry_async,
                self.execute,
                ctx,
                policy=getattr(self, "retry_policy", RetryPolicy()),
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
            )
        duration = (time.monotonic() - t0) * 1000
        result.duration_ms = duration
        return result


class NoOpExecutor(BaseExecutor):
    """Pass-through executor used in tests and as a placeholder."""

    name = "noop"

    async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
        return ExecutionResult(
            task_id=ctx.task_id,
            success=True,
            output={"noop": True, "payload": ctx.payload},
        )
