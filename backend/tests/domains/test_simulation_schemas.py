"""
Pure unit tests for Pydantic schemas defined in domains/goals/simulation.py.
No HTTP, no DB, no fixtures needed.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from rigpa.domains.goals.simulation import (
    ScenarioInfo,
    SimulationConfig,
    SimulationCreate,
    SimulationResponse,
    SimulationStepResponse,
    StepResult,
    _new_sim,
    _now,
)


# ── SimulationConfig ──────────────────────────────────────────────────────────

def test_config_defaults():
    cfg = SimulationConfig(scenario="baseline")
    assert cfg.steps == 10
    assert cfg.seed is None
    assert cfg.parameters == {}


def test_config_scenario_required():
    with pytest.raises(Exception):
        SimulationConfig()  # missing scenario


def test_config_steps_ge_1():
    with pytest.raises(Exception):
        SimulationConfig(scenario="x", steps=0)


def test_config_steps_le_1000():
    with pytest.raises(Exception):
        SimulationConfig(scenario="x", steps=1001)


def test_config_steps_boundary_1():
    cfg = SimulationConfig(scenario="x", steps=1)
    assert cfg.steps == 1


def test_config_steps_boundary_1000():
    cfg = SimulationConfig(scenario="x", steps=1000)
    assert cfg.steps == 1000


def test_config_seed():
    cfg = SimulationConfig(scenario="x", seed=42)
    assert cfg.seed == 42


def test_config_parameters():
    cfg = SimulationConfig(scenario="x", parameters={"noise": 0.1})
    assert cfg.parameters["noise"] == 0.1


def test_config_model_dump():
    cfg = SimulationConfig(scenario="baseline", steps=5)
    d = cfg.model_dump()
    assert d["scenario"] == "baseline"
    assert d["steps"] == 5


# ── SimulationCreate ──────────────────────────────────────────────────────────

def test_create_minimal():
    cfg = SimulationConfig(scenario="baseline")
    sc = SimulationCreate(goal_id="g1", config=cfg)
    assert sc.goal_id == "g1"
    assert sc.label is None


def test_create_with_label():
    cfg = SimulationConfig(scenario="baseline")
    sc = SimulationCreate(goal_id="g1", config=cfg, label="my-run")
    assert sc.label == "my-run"


# ── _new_sim helper ───────────────────────────────────────────────────────────

def test_new_sim_status_pending():
    cfg = SimulationConfig(scenario="baseline")
    sim = _new_sim(SimulationCreate(goal_id="g", config=cfg))
    assert sim["status"] == "pending"


def test_new_sim_has_id():
    cfg = SimulationConfig(scenario="baseline")
    sim = _new_sim(SimulationCreate(goal_id="g", config=cfg))
    assert "id" in sim
    assert len(sim["id"]) > 0


def test_new_sim_goal_id_stored():
    cfg = SimulationConfig(scenario="baseline")
    sim = _new_sim(SimulationCreate(goal_id="goal-xyz", config=cfg))
    assert sim["goal_id"] == "goal-xyz"


def test_new_sim_label_stored():
    cfg = SimulationConfig(scenario="baseline")
    sim = _new_sim(SimulationCreate(goal_id="g", config=cfg, label="lbl"))
    assert sim["label"] == "lbl"


def test_new_sim_result_none():
    cfg = SimulationConfig(scenario="baseline")
    sim = _new_sim(SimulationCreate(goal_id="g", config=cfg))
    assert sim["result"] is None
    assert sim["error"] is None


def test_new_sim_created_at_present():
    cfg = SimulationConfig(scenario="baseline")
    sim = _new_sim(SimulationCreate(goal_id="g", config=cfg))
    assert isinstance(sim["created_at"], datetime)


def test_new_sim_unique_ids():
    cfg = SimulationConfig(scenario="baseline")
    ids = {_new_sim(SimulationCreate(goal_id="g", config=cfg))["id"] for _ in range(5)}
    assert len(ids) == 5


# ── _now ──────────────────────────────────────────────────────────────────────

def test_now_returns_datetime():
    assert isinstance(_now(), datetime)


def test_now_is_utc():
    t = _now()
    assert t.tzinfo is not None


# ── StepResult ────────────────────────────────────────────────────────────────

def test_step_result_fields():
    sr = StepResult(step=0, state={"tick": 0}, reward=0.5, done=False)
    assert sr.step == 0
    assert sr.reward == 0.5
    assert sr.done is False


def test_step_result_done_true():
    sr = StepResult(step=9, state={"tick": 9}, reward=1.0, done=True)
    assert sr.done is True


# ── SimulationStepResponse ────────────────────────────────────────────────────

def test_step_response_construction():
    sr = StepResult(step=0, state={}, reward=0.0, done=False)
    resp = SimulationStepResponse(simulation_id="sim-1", steps=[sr])
    assert resp.simulation_id == "sim-1"
    assert len(resp.steps) == 1


def test_step_response_empty_steps():
    resp = SimulationStepResponse(simulation_id="sim-2", steps=[])
    assert resp.steps == []


# ── ScenarioInfo ──────────────────────────────────────────────────────────────

def test_scenario_info_fields():
    info = ScenarioInfo(
        key="baseline",
        description="A baseline",
        default_steps=10,
        parameters={"noise_std": 0.1},
    )
    assert info.key == "baseline"
    assert info.default_steps == 10
    assert info.parameters["noise_std"] == 0.1


def test_scenario_info_description():
    info = ScenarioInfo(key="x", description="desc", default_steps=5, parameters={})
    assert info.description == "desc"


# ── SimulationResponse ────────────────────────────────────────────────────────

def test_simulation_response_construction():
    now = datetime.now(timezone.utc)
    cfg = SimulationConfig(scenario="baseline")
    resp = SimulationResponse(
        id="sim-1", goal_id="g-1", label="lbl",
        status="pending", config=cfg,
        result=None, error=None, created_at=now,
    )
    assert resp.id == "sim-1"
    assert resp.status == "pending"
    assert resp.started_at is None
    assert resp.completed_at is None
