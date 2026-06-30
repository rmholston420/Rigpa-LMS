"""Tests for domains/goals/executor.py — BaseExecutor, NoOpExecutor, ExecutionContext, ExecutionResult."""
from __future__ import annotations

import pytest

from rigpa_lms.domains.goals.executor import (
    BaseExecutor,
    ExecutionContext,
    ExecutionResult,
    NoOpExecutor,
)


# ── ExecutionContext ──────────────────────────────────────────────────────────

def test_execution_context_required_fields():
    ctx = ExecutionContext(task_id="abc", payload={"key": "val"})
    assert ctx.task_id == "abc"
    assert ctx.payload["key"] == "val"
    assert isinstance(ctx.metadata, dict)


def test_execution_context_started_at_set():
    ctx = ExecutionContext(task_id="t", payload={})
    assert ctx.started_at is not None


# ── ExecutionResult ───────────────────────────────────────────────────────────

def test_execution_result_defaults():
    r = ExecutionResult(task_id="r1", success=True, output=None)
    assert r.error is None
    assert r.duration_ms == 0.0
    assert r.completed_at is not None


def test_execution_result_with_error():
    r = ExecutionResult(task_id="r2", success=False, output=None, error="oops")
    assert r.success is False
    assert r.error == "oops"


# ── NoOpExecutor ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_noop_execute_returns_payload():
    ex = NoOpExecutor()
    ctx = ExecutionContext(task_id="n1", payload={"a": 1})
    result = await ex.execute(ctx)
    assert result.success is True
    assert result.output["payload"] == {"a": 1}
    assert result.output["noop"] is True


@pytest.mark.asyncio
async def test_noop_run_sets_duration():
    ex = NoOpExecutor()
    ctx = ExecutionContext(task_id="n2", payload={})
    result = await ex.run(ctx)
    assert result.duration_ms >= 0


@pytest.mark.asyncio
async def test_noop_task_id_preserved():
    ex = NoOpExecutor()
    ctx = ExecutionContext(task_id="my-task", payload={})
    result = await ex.execute(ctx)
    assert result.task_id == "my-task"


# ── BaseExecutor is abstract ──────────────────────────────────────────────────

def test_base_executor_abstract():
    import inspect
    assert inspect.isabstract(BaseExecutor)


# ── Custom executor ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_custom_executor_success():
    class DoubleExecutor(BaseExecutor):
        name = "double"
        async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
            val = ctx.payload.get("n", 0) * 2
            return ExecutionResult(task_id=ctx.task_id, success=True, output={"result": val})

    ex = DoubleExecutor()
    ctx = ExecutionContext(task_id="d1", payload={"n": 7})
    r = await ex.execute(ctx)
    assert r.output["result"] == 14


@pytest.mark.asyncio
async def test_custom_executor_run_catches_exception():
    class AlwaysFailExecutor(BaseExecutor):
        name = "fail"
        async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
            raise RuntimeError("deliberate failure")

    ex = AlwaysFailExecutor()
    ctx = ExecutionContext(task_id="f1", payload={})
    result = await ex.run(ctx)
    assert result.success is False
    assert "deliberate failure" in result.error
