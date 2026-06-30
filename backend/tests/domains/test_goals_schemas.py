"""
Tests for domains/goals/schemas.py — all Pydantic v2 models.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from rigpa_lms.domains.goals.schemas import (
    ExecutionContext,
    GoalCreate,
    GoalResponse,
    GoalStatus,
    GoalStepResponse,
    GoalUpdate,
    StepResult,
)


# ── GoalStatus ────────────────────────────────────────────────────────────────

def test_goal_status_is_str_enum():
    assert isinstance(GoalStatus.pending, str)


def test_goal_status_all_values():
    expected = {"pending", "running", "completed", "failed", "paused"}
    actual = {s.value for s in GoalStatus}
    assert expected == actual


# ── GoalCreate ────────────────────────────────────────────────────────────────

def test_goal_create_minimal():
    g = GoalCreate(title="Learn dharma")
    assert g.title == "Learn dharma"
    assert g.priority == 5
    assert g.description is None
    assert g.context_json is None


def test_goal_create_with_description():
    g = GoalCreate(title="T", description="Long retreat")
    assert g.description == "Long retreat"


def test_goal_create_priority():
    g = GoalCreate(title="Hi-pri", priority=1)
    assert g.priority == 1


def test_goal_create_context_json():
    g = GoalCreate(title="T", context_json={"tradition": "vajrayana"})
    assert g.context_json["tradition"] == "vajrayana"


# ── GoalUpdate ────────────────────────────────────────────────────────────────

def test_goal_update_all_none_by_default():
    u = GoalUpdate()
    assert u.title is None
    assert u.description is None
    assert u.priority is None
    assert u.status is None


def test_goal_update_set_status():
    u = GoalUpdate(status=GoalStatus.paused)
    assert u.status == GoalStatus.paused


def test_goal_update_exclude_unset():
    u = GoalUpdate(priority=2)
    d = u.model_dump(exclude_unset=True)
    assert "priority" in d
    assert "title" not in d


def test_goal_update_set_title():
    u = GoalUpdate(title="New Title")
    assert u.title == "New Title"


# ── StepResult ────────────────────────────────────────────────────────────────

def test_step_result_fields():
    sr = StepResult(step_number=0, adapter_name="mock", status="completed")
    assert sr.step_number == 0
    assert sr.adapter_name == "mock"
    assert sr.output is None
    assert sr.error is None


def test_step_result_with_output():
    sr = StepResult(step_number=1, adapter_name="code", status="completed", output={"x": 1})
    assert sr.output == {"x": 1}


def test_step_result_with_error():
    sr = StepResult(step_number=0, adapter_name="llm", status="failed", error="timeout")
    assert sr.error == "timeout"


# ── ExecutionContext schema ───────────────────────────────────────────────────

def test_execution_context_required_fields():
    ctx = ExecutionContext(goal_id="g1", user_id="u1")
    assert ctx.goal_id == "g1"
    assert ctx.user_id == "u1"


def test_execution_context_defaults():
    ctx = ExecutionContext(goal_id="g", user_id="u")
    assert ctx.step_results == []
    assert ctx.metadata == {}


def test_execution_context_with_steps():
    sr = StepResult(step_number=0, adapter_name="mock", status="ok")
    ctx = ExecutionContext(goal_id="g", user_id="u", step_results=[sr])
    assert len(ctx.step_results) == 1


def test_execution_context_metadata():
    ctx = ExecutionContext(goal_id="g", user_id="u", metadata={"env": "test"})
    assert ctx.metadata["env"] == "test"


# ── GoalResponse ──────────────────────────────────────────────────────────────

def test_goal_response_construction():
    now = datetime.now(timezone.utc)
    resp = GoalResponse(
        id="id-1",
        user_id="u-1",
        title="Test goal",
        description=None,
        status="pending",
        priority=5,
        context_json=None,
        result_json=None,
        created_at=now,
        updated_at=now,
    )
    assert resp.id == "id-1"
    assert resp.status == "pending"


def test_goal_response_with_context_json():
    now = datetime.now(timezone.utc)
    resp = GoalResponse(
        id="id-2", user_id="u", title="T", description=None,
        status="running", priority=3, context_json={"k": "v"},
        result_json=None, created_at=now, updated_at=now,
    )
    assert resp.context_json["k"] == "v"


# ── GoalStepResponse ──────────────────────────────────────────────────────────

def test_goal_step_response():
    now = datetime.now(timezone.utc)
    step = GoalStepResponse(
        id="step-1", goal_id="g-1", step_number=0,
        adapter_name="mock", status="completed",
        input_json=None, output_json={"x": 1},
        error_message=None, created_at=now, updated_at=now,
    )
    assert step.step_number == 0
    assert step.output_json == {"x": 1}


def test_goal_step_response_error():
    now = datetime.now(timezone.utc)
    step = GoalStepResponse(
        id="step-2", goal_id="g-1", step_number=1,
        adapter_name="llm", status="failed",
        input_json=None, output_json=None,
        error_message="timeout", created_at=now, updated_at=now,
    )
    assert step.error_message == "timeout"
