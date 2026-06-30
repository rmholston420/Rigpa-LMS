"""Tests for domains/goals/executor.py — supervisor-adjacent patterns.

The v3 source does not yet export GoalSupervisor; this file tests the
NoOpExecutor pipeline end-to-end as a stand-in for supervisor behaviour,
and stubs supervisor-specific tests for future implementation.
"""
from __future__ import annotations

import asyncio
import pytest

from rigpa_lms.domains.goals.executor import (
    ExecutionContext,
    ExecutionResult,
    NoOpExecutor,
)


# ── Pipeline correctness (supervisor concern) ─────────────────────────────────

@pytest.mark.asyncio
async def test_sequential_execution():
    ex = NoOpExecutor()
    results = []
    for i in range(3):
        ctx = ExecutionContext(task_id=f"task-{i}", payload={"i": i})
        results.append(await ex.run(ctx))
    assert all(r.success for r in results)
    assert [r.output["payload"]["i"] for r in results] == [0, 1, 2]


@pytest.mark.asyncio
async def test_concurrent_execution():
    ex = NoOpExecutor()
    ctxs = [ExecutionContext(task_id=f"c-{i}", payload={"n": i}) for i in range(5)]
    results = await asyncio.gather(*[ex.run(c) for c in ctxs])
    assert len(results) == 5
    assert all(r.success for r in results)


@pytest.mark.asyncio
async def test_failed_task_does_not_block_others():
    class SometimesFailExecutor(NoOpExecutor):
        name = "sometimes_fail"
        async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
            if ctx.payload.get("fail"):
                raise RuntimeError("intentional")
            return ExecutionResult(task_id=ctx.task_id, success=True, output={})

    ex = SometimesFailExecutor()
    ctxs = [
        ExecutionContext(task_id="ok-1", payload={"fail": False}),
        ExecutionContext(task_id="bad", payload={"fail": True}),
        ExecutionContext(task_id="ok-2", payload={"fail": False}),
    ]
    results = await asyncio.gather(*[ex.run(c) for c in ctxs])
    assert results[0].success is True
    assert results[1].success is False
    assert results[2].success is True


@pytest.mark.asyncio
async def test_task_id_propagated():
    ex = NoOpExecutor()
    ctx = ExecutionContext(task_id="propagate-me", payload={})
    result = await ex.run(ctx)
    assert result.task_id == "propagate-me"


@pytest.mark.asyncio
async def test_metadata_accessible_in_execution():
    class MetaExecutor(NoOpExecutor):
        name = "meta"
        async def execute(self, ctx: ExecutionContext) -> ExecutionResult:
            env = ctx.metadata.get("env", "unknown")
            return ExecutionResult(task_id=ctx.task_id, success=True, output={"env": env})

    ex = MetaExecutor()
    ctx = ExecutionContext(task_id="m1", payload={}, metadata={"env": "test"})
    result = await ex.execute(ctx)
    assert result.output["env"] == "test"
