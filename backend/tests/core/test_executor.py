"""Tests for domains/goals/executor.py — BaseExecutor, NoOpExecutor, ExecutionContext."""
from __future__ import annotations

import pytest

from rigpa_lms.domains.goals.executor import (
    BaseExecutor,
    ExecutionContext,
    ExecutionResult,
    NoOpExecutor,
)


# ── ExecutionContext ──────────────────────────────────────────────────────────

def test_execution_context_fields():
    ctx = ExecutionContext(task_id="t1", payload={"k": "v"})
    assert ctx.task_id == "t1"
    assert ctx.payload == {"k": "v"}
    assert ctx.metadata == {}
    assert ctx.started_at is not None


def test_execution_context_with_metadata():
    ctx = ExecutionContext(task_id="t2", payload={}, metadata={"env": "test"})
    assert ctx.metadata["env"] == "test"


# ── ExecutionResult ───────────────────────────────────────────────────────────

def test_execution_result_success():
    r = ExecutionResult(task_id="t1", success=True, output={"ok": 1})
    assert r.success is True
    assert r.error is None
    assert r.duration_ms == 0.0


def test_execution_result_failure():
    r = ExecutionResult(task_id="t1", success=False, output=None, error="boom")
    assert r.success is False
    assert r.error == "boom"


# ── NoOpExecutor ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_noop_executor_name():
    ex = NoOpExecutor()
    assert ex.name == "noop"


@pytest.mark.asyncio
async def test_noop_executor_execute():
    ex = NoOpExecutor()
    ctx = ExecutionContext(task_id="t3", payload={"x": 42})
    result = await ex.execute(ctx)
    assert result.success is True
    assert result.output["noop"] is True
    assert result.output["payload"] == {"x": 42}


@pytest.mark.asyncio
async def test_noop_executor_run_wraps_execute():
    ex = NoOpExecutor()
    ctx = ExecutionContext(task_id="t4", payload={})
    result = await ex.run(ctx)
    assert result.success is True
    assert result.duration_ms >= 0.0


@pytest.mark.asyncio
async def test_base_executor_is_abstract():
    import inspect
    assert inspect.isabstract(BaseExecutor)


# ── Custom executor subclass ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_custom_executor_success():
    class AddExecutor(BaseExecutor):
        name = "add"
        async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
            total = sum(ctx.payload.values())
            return ExecutionResult(task_id=ctx.task_id, success=True, output={"sum": total})

    ex = AddExecutor()
    ctx = ExecutionContext(task_id="t5", payload={"a": 1, "b": 2})
    result = await ex.execute(ctx)
    assert result.output["sum"] == 3


@pytest.mark.asyncio
async def test_custom_executor_failure_captured_by_run():
    class BrokenExecutor(BaseExecutor):
        name = "broken"
        async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
            raise ValueError("forced error")

    ex = BrokenExecutor()
    ctx = ExecutionContext(task_id="t6", payload={})
    result = await ex.run(ctx)
    assert result.success is False
    assert "forced error" in result.error
