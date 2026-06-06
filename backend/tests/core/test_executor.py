"""Unit tests for GoalExecutor and GoalSupervisor."""
from __future__ import annotations

import asyncio
import uuid
import pytest

from rigpa.domains.goals.executor import (
    ExecutionContext,
    ExecutionStatus,
    GoalExecutor,
    get_executor,
)
from rigpa.domains.goals.supervisor import GoalSupervisor, get_supervisor


@pytest.mark.asyncio
async def test_executor_completes_successfully():
    executor = GoalExecutor()
    ctx = ExecutionContext(goal_id=uuid.uuid4())

    async def handler(c: ExecutionContext):
        return {"result": "ok"}

    result = await executor.execute(handler, ctx)
    assert result.status == ExecutionStatus.COMPLETED
    assert result.result == {"result": "ok"}


@pytest.mark.asyncio
async def test_executor_captures_exception():
    executor = GoalExecutor()
    ctx = ExecutionContext(goal_id=uuid.uuid4())

    async def bad_handler(c: ExecutionContext):
        raise ValueError("boom")

    result = await executor.execute(bad_handler, ctx)
    assert result.status == ExecutionStatus.FAILED
    assert "boom" in result.error


@pytest.mark.asyncio
async def test_executor_singleton_is_same_object():
    e1 = get_executor()
    e2 = get_executor()
    assert e1 is e2


@pytest.mark.asyncio
async def test_execution_context_defaults():
    ctx = ExecutionContext()
    assert ctx.status == ExecutionStatus.PENDING
    assert ctx.result is None
    assert ctx.error is None
    assert isinstance(ctx.execution_id, uuid.UUID)


@pytest.mark.asyncio
async def test_supervisor_submit_and_is_running():
    supervisor = GoalSupervisor()
    executor = GoalExecutor()
    ctx = ExecutionContext(goal_id=uuid.uuid4())

    async def slow_handler(c):
        await asyncio.sleep(0.05)
        return {"done": True}

    goal_id = str(uuid.uuid4())
    await supervisor.submit(goal_id, executor, slow_handler, ctx)
    # Give the task a tick to start
    await asyncio.sleep(0)
    assert supervisor.is_running(goal_id)
    # Wait for completion
    await asyncio.sleep(0.1)
    assert not supervisor.is_running(goal_id)


@pytest.mark.asyncio
async def test_supervisor_cancel():
    supervisor = GoalSupervisor()
    executor = GoalExecutor()
    ctx = ExecutionContext(goal_id=uuid.uuid4())

    async def long_handler(c):
        await asyncio.sleep(10)
        return {}

    goal_id = str(uuid.uuid4())
    await supervisor.submit(goal_id, executor, long_handler, ctx)
    await asyncio.sleep(0)
    cancelled = supervisor.cancel(goal_id)
    assert cancelled is True


@pytest.mark.asyncio
async def test_supervisor_active_goal_ids():
    supervisor = GoalSupervisor()
    executor = GoalExecutor()

    async def noop(c):
        await asyncio.sleep(0.05)
        return {}

    gid = str(uuid.uuid4())
    ctx = ExecutionContext(goal_id=uuid.uuid4())
    await supervisor.submit(gid, executor, noop, ctx)
    await asyncio.sleep(0)
    assert gid in supervisor.active_goal_ids()
