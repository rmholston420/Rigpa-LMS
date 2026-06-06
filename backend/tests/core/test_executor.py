"""Tests for GoalExecutor and ExecutionContext."""
from __future__ import annotations

import uuid
import asyncio
import pytest

from rigpa.domains.goals.executor import (
    GoalExecutor,
    ExecutionContext,
    ExecutionStatus,
    get_executor,
)


async def _fast_handler(ctx: ExecutionContext) -> dict:
    return {"done": True, "goal_id": str(ctx.goal_id)}


async def _slow_handler(ctx: ExecutionContext) -> dict:
    await asyncio.sleep(30)
    return {}


async def _failing_handler(ctx: ExecutionContext) -> dict:
    raise RuntimeError("intentional failure")


@pytest.mark.asyncio
async def test_execute_completes_successfully():
    executor = GoalExecutor()
    ctx = ExecutionContext(goal_id=uuid.uuid4())
    result_ctx = await executor.execute(_fast_handler, ctx)
    assert result_ctx.status == ExecutionStatus.COMPLETED
    assert result_ctx.result == {"done": True, "goal_id": str(ctx.goal_id)}


@pytest.mark.asyncio
async def test_execute_records_failure():
    executor = GoalExecutor()
    ctx = ExecutionContext(goal_id=uuid.uuid4())
    result_ctx = await executor.execute(_failing_handler, ctx)
    assert result_ctx.status == ExecutionStatus.FAILED
    assert "intentional failure" in result_ctx.error


@pytest.mark.asyncio
async def test_execution_context_defaults():
    ctx = ExecutionContext()
    assert ctx.status == ExecutionStatus.PENDING
    assert ctx.result is None
    assert isinstance(ctx.execution_id, uuid.UUID)


@pytest.mark.asyncio
async def test_active_executions_tracked_and_cleared():
    executor = GoalExecutor()
    ctx = ExecutionContext(goal_id=uuid.uuid4())
    await executor.execute(_fast_handler, ctx)
    # After completion the execution is removed from active
    assert ctx.execution_id not in executor.active_executions


@pytest.mark.asyncio
async def test_supervisor_cancel():
    """cancel(execution_id) returns False when task is not in-flight."""
    executor = GoalExecutor()
    fake_id = uuid.uuid4()
    result = await executor.cancel(fake_id)
    assert result is False


@pytest.mark.asyncio
async def test_get_executor_singleton():
    e1 = get_executor()
    e2 = get_executor()
    assert e1 is e2
