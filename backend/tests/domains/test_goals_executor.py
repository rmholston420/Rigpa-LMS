"""
Tests for domains/goals/executor.py — ExecutionContext, ExecutionStatus,
GoalExecutor, and get_executor().
"""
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


# ── ExecutionStatus enum ──────────────────────────────────────────────────────

def test_execution_status_is_str_enum():
    assert isinstance(ExecutionStatus.PENDING, str)


def test_execution_status_pending():
    assert ExecutionStatus.PENDING == "pending"


def test_execution_status_running():
    assert ExecutionStatus.RUNNING == "running"


def test_execution_status_completed():
    assert ExecutionStatus.COMPLETED == "completed"


def test_execution_status_failed():
    assert ExecutionStatus.FAILED == "failed"


def test_execution_status_cancelled():
    assert ExecutionStatus.CANCELLED == "cancelled"


# ── ExecutionContext dataclass ────────────────────────────────────────────────

def test_context_defaults():
    ctx = ExecutionContext()
    assert ctx.status == ExecutionStatus.PENDING
    assert ctx.result is None
    assert ctx.error is None
    assert isinstance(ctx.execution_id, uuid.UUID)
    assert ctx.parameters == {}
    assert ctx.metadata == {}


def test_context_goal_id():
    gid = uuid.uuid4()
    ctx = ExecutionContext(goal_id=gid)
    assert ctx.goal_id == gid


def test_context_parameters():
    ctx = ExecutionContext(parameters={"user": "u1", "env": "test"})
    assert ctx.parameters["user"] == "u1"


def test_context_metadata():
    ctx = ExecutionContext(metadata={"source": "test"})
    assert ctx.metadata["source"] == "test"


def test_context_unique_execution_ids():
    ids = {ExecutionContext().execution_id for _ in range(10)}
    assert len(ids) == 10


# ── GoalExecutor.execute — success path ──────────────────────────────────────

@pytest.mark.asyncio
async def test_execute_success_status():
    executor = GoalExecutor()
    ctx = ExecutionContext()

    async def handler(c):
        return {"ok": True}

    result = await executor.execute(handler, ctx)
    assert result.status == ExecutionStatus.COMPLETED


@pytest.mark.asyncio
async def test_execute_success_result():
    executor = GoalExecutor()
    ctx = ExecutionContext()

    async def handler(c):
        return {"data": 42}

    result = await executor.execute(handler, ctx)
    assert result.result == {"data": 42}


@pytest.mark.asyncio
async def test_execute_success_no_error():
    executor = GoalExecutor()
    ctx = ExecutionContext()

    async def handler(c):
        return {}

    result = await executor.execute(handler, ctx)
    assert result.error is None


# ── GoalExecutor.execute — failure path ──────────────────────────────────────

@pytest.mark.asyncio
async def test_execute_failure_status():
    executor = GoalExecutor()
    ctx = ExecutionContext()

    async def bad_handler(c):
        raise RuntimeError("boom")

    result = await executor.execute(bad_handler, ctx)
    assert result.status == ExecutionStatus.FAILED


@pytest.mark.asyncio
async def test_execute_failure_error_message():
    executor = GoalExecutor()
    ctx = ExecutionContext()

    async def bad_handler(c):
        raise ValueError("bad value")

    result = await executor.execute(bad_handler, ctx)
    assert "bad value" in result.error


# ── GoalExecutor — active tracking ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_execute_removes_from_active_after_completion():
    executor = GoalExecutor()
    ctx = ExecutionContext()

    async def handler(c):
        return {}

    await executor.execute(handler, ctx)
    assert ctx.execution_id not in executor._active


@pytest.mark.asyncio
async def test_active_executions_property_is_list():
    executor = GoalExecutor()
    assert isinstance(executor.active_executions, list)


# ── GoalExecutor.cancel ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_cancel_nonexistent_returns_false():
    executor = GoalExecutor()
    result = await executor.cancel(uuid.uuid4())
    assert result is False


# ── get_executor singleton ────────────────────────────────────────────────────

def test_get_executor_same_instance():
    assert get_executor() is get_executor()


def test_get_executor_type():
    assert isinstance(get_executor(), GoalExecutor)
