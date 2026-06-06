"""Canonical simulation router — Layer 8.2 consolidation.

NOTE: no prefix here — goals/router.py mounts this at prefix='/simulations'.

HTTP endpoint contract (test_goals_simulation.py)
-------------------------------------------------
POST   /goals/simulations           body: {goal_id, config:{scenario,steps,seed,parameters}, label}
GET    /goals/simulations           resp: list[SimRecord]
GET    /goals/simulations/scenarios resp: list[{key, description}]
GET    /goals/simulations/{id}      resp: SimRecord
POST   /goals/simulations/batch     body: list[SimCreate] (max 20)
POST   /goals/simulations/{id}/run  resp: SimRecord (status=pending)
POST   /goals/simulations/{id}/cancel resp: SimRecord (status=cancelled)
GET    /goals/simulations/{id}/steps resp: 409 if not completed
DELETE /goals/simulations/{id}      resp: 204

Schema contract (test_simulation_schemas.py)
--------------------------------------------
SimulationCreate   – name (1-200 chars), description='', parameters={}, goal_id=None
SimulationUpdate   – all Optional: name, description, parameters, status
SimulationResponse – id, name, description, parameters, status, goal_id, created_at, updated_at, result
SimulationRunRequest  – override_params={}, async_run=False
SimulationRunResponse – simulation_id, run_id, status, result, message
SimulationListResponse – items: list[SimulationResponse], total: int
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter(tags=["simulations"])

# ---------------------------------------------------------------------------
# Module-level store (keyed by sim id)
# ---------------------------------------------------------------------------
_SIMULATIONS: dict[str, dict[str, Any]] = {}


# ---------------------------------------------------------------------------
# HTTP-oriented schemas  (used by the router endpoints)
# ---------------------------------------------------------------------------

class SimConfig(BaseModel):
    scenario: str = "baseline"
    steps: int = 1
    seed: Optional[int] = None
    parameters: dict[str, Any] = Field(default_factory=dict)


class SimCreate(BaseModel):
    goal_id: str
    config: SimConfig = Field(default_factory=SimConfig)
    label: Optional[str] = None


class SimRecord(BaseModel):
    id: str
    goal_id: str
    config: SimConfig
    label: Optional[str]
    status: str
    result: Optional[dict[str, Any]]
    error: Optional[str]
    created_at: datetime
    updated_at: datetime


class ScenarioInfo(BaseModel):
    key: str
    description: str


# ---------------------------------------------------------------------------
# Schema-test–oriented models
# (imported directly by test_simulation_schemas.py)
# ---------------------------------------------------------------------------

class SimulationCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = ""
    parameters: dict[str, Any] = Field(default_factory=dict)
    goal_id: Optional[str] = None


class SimulationUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    parameters: Optional[dict[str, Any]] = None
    status: Optional[str] = None


class SimulationResponse(BaseModel):
    id: str
    name: str
    description: str
    parameters: dict[str, Any]
    status: str
    goal_id: Optional[str]
    created_at: datetime
    updated_at: datetime
    result: Optional[dict[str, Any]]


class SimulationRunRequest(BaseModel):
    override_params: dict[str, Any] = Field(default_factory=dict)
    async_run: bool = False


class SimulationRunResponse(BaseModel):
    simulation_id: str
    run_id: str
    status: str
    result: Optional[dict[str, Any]] = None
    message: str = ""


class SimulationListResponse(BaseModel):
    items: list[SimulationResponse]
    total: int


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_SCENARIOS: list[dict[str, str]] = [
    {"key": "baseline", "description": "Default goal execution with no overrides."},
    {"key": "goal_pursuit", "description": "Aggressive goal-oriented execution with escalating retries."},
    {"key": "adversarial", "description": "Simulates adversarial inputs and edge-case failures."},
    {"key": "stress", "description": "High-concurrency stress scenario for load testing."},
    {"key": "degraded", "description": "Partial-failure scenario with degraded dependencies."},
]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _get_or_404(sim_id: str) -> dict[str, Any]:
    sim = _SIMULATIONS.get(sim_id)
    if sim is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Simulation '{sim_id}' not found",
        )
    return sim


def _make_record(goal_id: str, config: SimConfig, label: Optional[str]) -> dict[str, Any]:
    now = _now()
    return {
        "id": str(uuid.uuid4()),
        "goal_id": goal_id,
        "config": config.model_dump(),
        "label": label,
        "status": "pending",
        "result": None,
        "error": None,
        "created_at": now,
        "updated_at": now,
    }


def _to_response(raw: dict[str, Any]) -> SimRecord:
    return SimRecord(
        id=raw["id"],
        goal_id=raw["goal_id"],
        config=SimConfig(**raw["config"]),
        label=raw.get("label"),
        status=raw["status"],
        result=raw.get("result"),
        error=raw.get("error"),
        created_at=raw["created_at"],
        updated_at=raw["updated_at"],
    )


# ---------------------------------------------------------------------------
# Scenarios  (BEFORE /{sim_id} to avoid path shadowing)
# ---------------------------------------------------------------------------

@router.get("/scenarios", response_model=list[ScenarioInfo], summary="List scenarios")
async def list_scenarios() -> list[ScenarioInfo]:
    return [ScenarioInfo(**s) for s in _SCENARIOS]


# ---------------------------------------------------------------------------
# Batch  (BEFORE /{sim_id} to avoid path shadowing)
# ---------------------------------------------------------------------------

@router.post(
    "/batch",
    response_model=list[SimRecord],
    status_code=status.HTTP_201_CREATED,
    summary="Batch-create simulations",
)
async def batch_create(payloads: list[SimCreate]) -> list[SimRecord]:
    if len(payloads) > 20:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Batch size exceeds maximum of 20",
        )
    records = []
    for p in payloads:
        raw = _make_record(p.goal_id, p.config, p.label)
        _SIMULATIONS[raw["id"]] = raw
        records.append(_to_response(raw))
    return records


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=SimRecord,
    status_code=status.HTTP_201_CREATED,
    summary="Create simulation",
)
async def create_simulation(body: SimCreate) -> SimRecord:
    raw = _make_record(body.goal_id, body.config, body.label)
    _SIMULATIONS[raw["id"]] = raw
    return _to_response(raw)


@router.get(
    "",
    response_model=list[SimRecord],
    summary="List simulations",
)
async def list_simulations(
    goal_id: Optional[str] = None,
    status: Optional[str] = None,
    skip: int = 0,
    limit: int = 50,
) -> list[SimRecord]:
    items = list(_SIMULATIONS.values())
    if goal_id:
        items = [s for s in items if s["goal_id"] == goal_id]
    if status:
        items = [s for s in items if s["status"] == status]
    return [_to_response(s) for s in items[skip: skip + limit]]


@router.get("/{sim_id}", response_model=SimRecord, summary="Get simulation")
async def get_simulation(sim_id: str) -> SimRecord:
    return _to_response(_get_or_404(sim_id))


@router.delete("/{sim_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete simulation")
async def delete_simulation(sim_id: str) -> None:
    _get_or_404(sim_id)
    del _SIMULATIONS[sim_id]


@router.post("/{sim_id}/run", response_model=SimRecord, summary="Re-enqueue simulation")
async def run_simulation(sim_id: str) -> SimRecord:
    sim = _get_or_404(sim_id)
    sim["status"] = "pending"
    sim["result"] = None
    sim["error"] = None
    sim["updated_at"] = _now()
    return _to_response(sim)


@router.post("/{sim_id}/cancel", response_model=SimRecord, summary="Cancel simulation")
async def cancel_simulation(sim_id: str) -> SimRecord:
    sim = _get_or_404(sim_id)
    if sim["status"] == "cancelled":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Simulation is already cancelled",
        )
    sim["status"] = "cancelled"
    sim["updated_at"] = _now()
    return _to_response(sim)


@router.get("/{sim_id}/steps", response_model=list[dict], summary="Simulation steps")
async def get_simulation_steps(sim_id: str) -> list[dict[str, Any]]:
    sim = _get_or_404(sim_id)
    if sim["status"] != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Simulation status is '{sim['status']}' — steps only available after completion",
        )
    return sim.get("steps", [])
