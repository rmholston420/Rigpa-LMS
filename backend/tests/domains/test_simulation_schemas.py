"""Tests for domains/goals/simulation.py schemas and helper functions."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from rigpa_lms.domains.goals.simulation import (
    SimulationCreate,
    SimulationListResponse,
    SimulationResponse,
    SimulationRunRequest,
    SimulationRunResponse,
    SimulationUpdate,
    _now,
)


# ── _now helper ───────────────────────────────────────────────────────────────

def test_now_returns_datetime():
    t = _now()
    assert isinstance(t, datetime)


def test_now_is_utc():
    t = _now()
    assert t.tzinfo is not None


# ── SimulationCreate ──────────────────────────────────────────────────────────

def test_simulation_create_required_name():
    sc = SimulationCreate(name="Test Sim")
    assert sc.name == "Test Sim"
    assert sc.description == ""
    assert sc.parameters == {}
    assert sc.goal_id is None


def test_simulation_create_with_all_fields():
    sc = SimulationCreate(
        name="Full Sim",
        description="A full simulation",
        parameters={"steps": 100},
        goal_id="goal-abc",
    )
    assert sc.description == "A full simulation"
    assert sc.parameters["steps"] == 100
    assert sc.goal_id == "goal-abc"


def test_simulation_create_name_min_length():
    with pytest.raises(Exception):
        SimulationCreate(name="")


def test_simulation_create_name_max_length():
    with pytest.raises(Exception):
        SimulationCreate(name="x" * 201)


# ── SimulationUpdate ──────────────────────────────────────────────────────────

def test_simulation_update_all_optional():
    u = SimulationUpdate()
    assert u.name is None
    assert u.description is None
    assert u.parameters is None
    assert u.status is None


def test_simulation_update_partial():
    u = SimulationUpdate(status="running")
    assert u.status == "running"
    assert u.name is None


def test_simulation_update_model_dump():
    u = SimulationUpdate(name="New Name")
    d = u.model_dump(exclude_unset=True)
    assert "name" in d
    assert "status" not in d


# ── SimulationResponse ────────────────────────────────────────────────────────

def test_simulation_response_construction():
    now = _now()
    resp = SimulationResponse(
        id="sim-1",
        name="Test",
        description="",
        parameters={},
        status="created",
        goal_id=None,
        created_at=now,
        updated_at=now,
        result=None,
    )
    assert resp.id == "sim-1"
    assert resp.status == "created"
    assert resp.result is None


def test_simulation_response_with_result():
    now = _now()
    resp = SimulationResponse(
        id="sim-2",
        name="Done",
        description="",
        parameters={},
        status="completed",
        goal_id="g1",
        created_at=now,
        updated_at=now,
        result={"score": 0.95},
    )
    assert resp.result["score"] == 0.95
    assert resp.goal_id == "g1"


# ── SimulationRunRequest / Response ───────────────────────────────────────────

def test_simulation_run_request_defaults():
    req = SimulationRunRequest()
    assert req.override_params == {}
    assert req.async_run is False


def test_simulation_run_request_async():
    req = SimulationRunRequest(override_params={"n": 10}, async_run=True)
    assert req.async_run is True
    assert req.override_params["n"] == 10


def test_simulation_run_response_fields():
    resp = SimulationRunResponse(
        simulation_id="s1",
        run_id="r1",
        status="completed",
        result={"outcome": "ok"},
        message="done",
    )
    assert resp.simulation_id == "s1"
    assert resp.status == "completed"


# ── SimulationListResponse ────────────────────────────────────────────────────

def test_simulation_list_response_empty():
    lr = SimulationListResponse(items=[], total=0)
    assert lr.items == []
    assert lr.total == 0


def test_simulation_list_response_with_items():
    now = _now()
    item = SimulationResponse(
        id="s", name="S", description="", parameters={},
        status="created", goal_id=None,
        created_at=now, updated_at=now, result=None,
    )
    lr = SimulationListResponse(items=[item], total=1)
    assert len(lr.items) == 1
    assert lr.total == 1
