"""
Tests for domains/goals/supervisor.py — GoalSupervisor lifecycle management.
"""
from __future__ import annotations

import asyncio

import pytest

from rigpa.domains.goals.executor import ExecutionContext, GoalExecutor
from rigpa.domains.goals.supervisor import GoalSupervisor, get_supervisor


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _noop_handler(ctx):
    return {"ok": True}


async def _slow_handler(ctx):
    await asyncio.sleep(60)
    return {}


def _make_executor():
    return GoalExecutor()


# ── submit ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_submit_creates_task():
    sv = GoalSupervisor()
    ctx = ExecutionContext()
    await sv.submit("goal-a", _make_executor(), _noop_handler, ctx)
    assert "goal-a" in sv._tasks
    await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_submit_puts_event_in_queue():
    sv = GoalSupervisor()
    ctx = ExecutionContext()
    await sv.submit("goal-q", _make_executor(), _noop_handler, ctx)
    event = await asyncio.wait_for(sv._queue.get(), timeout=1.0)
    assert event["event"] == "submitted"
    assert event["goal_id"] == "goal-q"


@pytest.mark.asyncio
async def test_submit_idempotent_while_running():
    sv = GoalSupervisor()
    ctx = ExecutionContext()
    executor = _make_executor()
    await sv.submit("goal-b", executor, _slow_handler, ctx)
    # submit again while task is alive — should be a no-op (no second task)
    await sv.submit("goal-b", executor, _slow_handler, ctx)
    assert len([k for k in sv._tasks if k == "goal-b"]) == 1
    sv.cancel("goal-b")
    await asyncio.sleep(0)


# ── is_running ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_is_running_true_while_running():
    sv = GoalSupervisor()
    ctx = ExecutionContext()
    await sv.submit("running-goal", _make_executor(), _slow_handler, ctx)
    assert sv.is_running("running-goal") is True
    sv.cancel("running-goal")
    await asyncio.sleep(0)


def test_is_running_false_for_unknown():
    sv = GoalSupervisor()
    assert sv.is_running("ghost") is False


@pytest.mark.asyncio
async def test_is_running_false_after_completion():
    sv = GoalSupervisor()
    ctx = ExecutionContext()
    await sv.submit("done-goal", _make_executor(), _noop_handler, ctx)
    # allow task to complete
    await asyncio.sleep(0.05)
    assert sv.is_running("done-goal") is False


# ── active_goal_ids ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_active_goal_ids_includes_running():
    sv = GoalSupervisor()
    ctx = ExecutionContext()
    await sv.submit("active-id-test", _make_executor(), _slow_handler, ctx)
    assert "active-id-test" in sv.active_goal_ids()
    sv.cancel("active-id-test")
    await asyncio.sleep(0)


def test_active_goal_ids_empty_initially():
    sv = GoalSupervisor()
    assert sv.active_goal_ids() == []


# ── pause / resume / cancel ───────────────────────────────────────────────────

def test_pause_unknown_returns_false():
    assert GoalSupervisor().pause("ghost") is False


def test_resume_unknown_returns_false():
    assert GoalSupervisor().resume("ghost") is False


def test_cancel_unknown_returns_false():
    assert GoalSupervisor().cancel("ghost") is False


# ── get_supervisor singleton ──────────────────────────────────────────────────

def test_get_supervisor_singleton():
    assert get_supervisor() is get_supervisor()


def test_get_supervisor_type():
    assert isinstance(get_supervisor(), GoalSupervisor)
