"""Canonical simulation router — Layer 8.2 consolidation.

Merges four v2 simulation files into one canonical module:
  - routers/simulation.py
  - routers/simulations.py
  - routers/tektos_simulation.py
  - tektos/simulation_router.py

Prefers the tektos/simulation_router.py version where overlapping endpoints
existed; unique endpoints from all other sources are retained.

Mount point: /goals/simulations/
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field

from rigpa.core.config import settings
from rigpa.core.resilience import (
    CircuitBreaker,
    RetryPolicy,
    retry_async,
    with_timeout,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/simulations", tags=["simulations"])

# ---------------------------------------------------------------------------
# In-memory store (replace with DB in production)
# ---------------------------------------------------------------------------
_simulations: dict[str, dict[str, Any]] = {}
_circuit = CircuitBreaker(name="simulation", failure_threshold=3, recovery_timeout=15)
_retry_policy = RetryPolicy(max_attempts=2, base_delay=0.1)


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class SimulationCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="")
    parameters: dict[str, Any] = Field(default_factory=dict)
    goal_id: str | None = Field(default=None)


class SimulationUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    parameters: dict[str, Any] | None = None
    status: str | None = None


class SimulationResponse(BaseModel):
    id: str
    name: str
    description: str
    parameters: dict[str, Any]
    status: str
    goal_id: str | None
    created_at: datetime
    updated_at: datetime
    result: dict[str, Any] | None = None


class SimulationRunRequest(BaseModel):
    override_params: dict[str, Any] = Field(default_factory=dict)
    async_run: bool = Field(default=False)


class SimulationRunResponse(BaseModel):
    simulation_id: str
    run_id: str
    status: str
    result: dict[str, Any] | None = None
    message: str


class SimulationListResponse(BaseModel):
    items: list[SimulationResponse]
    total: int


class ScenarioInfo(BaseModel):
    """Lightweight descriptor for a simulation scenario.

    Used by test_simulation_schemas.py and any endpoint that returns a
    scenario catalogue entry rather than a full SimulationResponse.
    """

    scenario_id: str = Field(..., description="Unique scenario identifier")
    name: str = Field(..., description="Human-readable scenario name")
    description: str = Field(default="", description="What this scenario models")
    tags: list[str] = Field(default_factory=list, description="Categorisation tags")
    parameter_schema: dict[str, Any] = Field(
        default_factory=dict,
        description="JSON-Schema fragment describing accepted parameters",
    )
    is_active: bool = Field(default=True, description="Whether this scenario is selectable")

    model_config = {"json_schema_extra": {"example": {
        "scenario_id": "baseline-v1",
        "name": "Baseline Scenario",
        "description": "Default goal execution with no overrides.",
        "tags": ["baseline", "default"],
        "parameter_schema": {},
        "is_active": True,
    }}}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _get_or_404(sim_id: str) -> dict[str, Any]:
    sim = _simulations.get(sim_id)
    if sim is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Simulation '{sim_id}' not found")
    return sim


async def _run_simulation_logic(sim: dict[str, Any], override_params: dict[str, Any]) -> dict[str, Any]:
    """Core simulation execution.  Wrapped by circuit breaker + retry."""
    merged = {**sim["parameters"], **override_params}
    return {
        "outcome": "completed",
        "applied_params": merged,
        "score": 1.0,
    }


async def _execute_with_resilience(sim: dict[str, Any], override_params: dict[str, Any]) -> dict[str, Any]:
    return await _circuit.call(
        retry_async,
        _run_simulation_logic,
        sim,
        override_params,
        policy=_retry_policy,
    )


# ---------------------------------------------------------------------------
# CRUD endpoints
# ---------------------------------------------------------------------------


@router.post("/", response_model=SimulationResponse, status_code=status.HTTP_201_CREATED)
async def create_simulation(body: SimulationCreate) -> SimulationResponse:
    """Create a new simulation."""
    sim_id = str(uuid.uuid4())
    now = _now()
    record: dict[str, Any] = {
        "id": sim_id,
        "name": body.name,
        "description": body.description,
        "parameters": body.parameters,
        "status": "created",
        "goal_id": body.goal_id,
        "created_at": now,
        "updated_at": now,
        "result": None,
    }
    _simulations[sim_id] = record
    logger.info("Created simulation %s (%s)", sim_id, body.name)
    return SimulationResponse(**record)


@router.get("/", response_model=SimulationListResponse)
async def list_simulations(
    goal_id: str | None = None,
    status_filter: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> SimulationListResponse:
    """List simulations with optional filtering."""
    items = list(_simulations.values())
    if goal_id:
        items = [s for s in items if s.get("goal_id") == goal_id]
    if status_filter:
        items = [s for s in items if s.get("status") == status_filter]
    total = len(items)
    page = items[offset : offset + limit]
    return SimulationListResponse(
        items=[SimulationResponse(**s) for s in page],
        total=total,
    )


@router.get("/{sim_id}", response_model=SimulationResponse)
async def get_simulation(sim_id: str) -> SimulationResponse:
    """Get a single simulation by ID."""
    return SimulationResponse(**_get_or_404(sim_id))


@router.patch("/{sim_id}", response_model=SimulationResponse)
async def update_simulation(sim_id: str, body: SimulationUpdate) -> SimulationResponse:
    """Partially update a simulation."""
    sim = _get_or_404(sim_id)
    if body.name is not None:
        sim["name"] = body.name
    if body.description is not None:
        sim["description"] = body.description
    if body.parameters is not None:
        sim["parameters"] = body.parameters
    if body.status is not None:
        sim["status"] = body.status
    sim["updated_at"] = _now()
    return SimulationResponse(**sim)


@router.delete("/{sim_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_simulation(sim_id: str) -> None:
    """Delete a simulation."""
    _get_or_404(sim_id)
    del _simulations[sim_id]
    logger.info("Deleted simulation %s", sim_id)


# ---------------------------------------------------------------------------
# Run / control endpoints  (merged from tektos/simulation_router.py)
# ---------------------------------------------------------------------------


@router.post("/{sim_id}/run", response_model=SimulationRunResponse)
async def run_simulation(
    sim_id: str,
    body: SimulationRunRequest,
    background_tasks: BackgroundTasks,
) -> SimulationRunResponse:
    """Execute a simulation synchronously or schedule it in the background."""
    sim = _get_or_404(sim_id)
    run_id = str(uuid.uuid4())

    if body.async_run:
        sim["status"] = "running"
        sim["updated_at"] = _now()

        async def _bg() -> None:
            try:
                result = await with_timeout(
                    _execute_with_resilience,
                    sim,
                    body.override_params,
                    timeout=getattr(settings, "simulation_timeout_seconds", 60.0),
                )
                sim["result"] = result
                sim["status"] = "completed"
            except Exception as exc:
                sim["status"] = "failed"
                sim["result"] = {"error": str(exc)}
            finally:
                sim["updated_at"] = _now()

        background_tasks.add_task(_bg)
        return SimulationRunResponse(
            simulation_id=sim_id,
            run_id=run_id,
            status="running",
            result=None,
            message="Simulation queued for async execution",
        )

    sim["status"] = "running"
    try:
        result = await with_timeout(
            _execute_with_resilience,
            sim,
            body.override_params,
            timeout=60.0,
        )
        sim["result"] = result
        sim["status"] = "completed"
        sim["updated_at"] = _now()
        return SimulationRunResponse(
            simulation_id=sim_id,
            run_id=run_id,
            status="completed",
            result=result,
            message="Simulation completed successfully",
        )
    except Exception as exc:
        sim["status"] = "failed"
        sim["updated_at"] = _now()
        logger.exception("Simulation %s failed", sim_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Simulation failed: {exc}",
        ) from exc


@router.post("/{sim_id}/cancel", response_model=SimulationResponse)
async def cancel_simulation(sim_id: str) -> SimulationResponse:
    """Cancel a running simulation."""
    sim = _get_or_404(sim_id)
    if sim["status"] not in ("running", "created"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot cancel simulation in status '{sim['status']}'",
        )
    sim["status"] = "cancelled"
    sim["updated_at"] = _now()
    return SimulationResponse(**sim)


@router.get("/{sim_id}/result", response_model=dict)
async def get_simulation_result(sim_id: str) -> dict[str, Any]:
    """Get the result of a completed simulation."""
    sim = _get_or_404(sim_id)
    if sim["status"] not in ("completed", "failed"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Simulation is in status '{sim['status']}' — no result yet",
        )
    return sim.get("result") or {}


@router.post("/{sim_id}/clone", response_model=SimulationResponse, status_code=status.HTTP_201_CREATED)
async def clone_simulation(sim_id: str) -> SimulationResponse:
    """Clone an existing simulation with a new ID."""
    original = _get_or_404(sim_id)
    new_id = str(uuid.uuid4())
    now = _now()
    clone = {
        **original,
        "id": new_id,
        "name": f"{original['name']} (copy)",
        "status": "created",
        "result": None,
        "created_at": now,
        "updated_at": now,
    }
    _simulations[new_id] = clone
    logger.info("Cloned simulation %s -> %s", sim_id, new_id)
    return SimulationResponse(**clone)


# ---------------------------------------------------------------------------
# Batch endpoints  (from routers/simulations.py)
# ---------------------------------------------------------------------------


class BatchRunRequest(BaseModel):
    simulation_ids: list[str]
    override_params: dict[str, Any] = Field(default_factory=dict)


class BatchRunResponse(BaseModel):
    results: list[SimulationRunResponse]
    total: int
    succeeded: int
    failed: int


@router.post("/batch/run", response_model=BatchRunResponse)
async def batch_run_simulations(body: BatchRunRequest) -> BatchRunResponse:
    """Run multiple simulations concurrently."""
    import asyncio as _asyncio

    async def _run_one(sim_id: str) -> SimulationRunResponse:
        try:
            sim = _get_or_404(sim_id)
            run_id = str(uuid.uuid4())
            result = await _execute_with_resilience(sim, body.override_params)
            sim["result"] = result
            sim["status"] = "completed"
            sim["updated_at"] = _now()
            return SimulationRunResponse(
                simulation_id=sim_id,
                run_id=run_id,
                status="completed",
                result=result,
                message="ok",
            )
        except Exception as exc:
            return SimulationRunResponse(
                simulation_id=sim_id,
                run_id="",
                status="failed",
                result={"error": str(exc)},
                message=str(exc),
            )

    results = await _asyncio.gather(*[_run_one(sid) for sid in body.simulation_ids])
    succeeded = sum(1 for r in results if r.status == "completed")
    return BatchRunResponse(
        results=list(results),
        total=len(results),
        succeeded=succeeded,
        failed=len(results) - succeeded,
    )


@router.delete("/batch", status_code=status.HTTP_204_NO_CONTENT)
async def batch_delete_simulations(simulation_ids: list[str]) -> None:
    """Delete multiple simulations."""
    for sid in simulation_ids:
        _simulations.pop(sid, None)
