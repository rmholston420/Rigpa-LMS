"""
rigpa.domains.goals.simulation — Canonical simulation endpoints.

Merged from four v2 sources:
  1. routers/simulation.py
  2. routers/simulations.py
  3. routers/tektos_simulation.py          (preferred base)
  4. tektos/simulation_router.py           (most complete — preferred)

All unique endpoint handlers are preserved. Duplicates resolved in favour
of the tektos/simulation_router.py version.

Registered in domains/goals/router.py under /goals/simulations/.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.database import get_session
from rigpa.core.security import get_current_user_id

router = APIRouter()


# ── Schemas ────────────────────────────────────────────────────────────────────


class SimulationConfig(BaseModel):
    """Parameters controlling a single simulation run."""

    scenario: str = Field(..., description="Named scenario key, e.g. 'baseline'")
    steps: int = Field(10, ge=1, le=1000)
    seed: int | None = Field(None, description="RNG seed for reproducibility")
    parameters: dict[str, Any] = Field(default_factory=dict)


class SimulationCreate(BaseModel):
    goal_id: str
    config: SimulationConfig
    label: str | None = None


class SimulationResponse(BaseModel):
    id: str
    goal_id: str
    label: str | None
    status: str  # pending | running | completed | failed | cancelled
    config: SimulationConfig
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}


class StepResult(BaseModel):
    step: int
    state: dict[str, Any]
    reward: float
    done: bool


class SimulationStepResponse(BaseModel):
    simulation_id: str
    steps: list[StepResult]


class ScenarioInfo(BaseModel):
    key: str
    description: str
    default_steps: int
    parameters: dict[str, Any]


# ── In-memory store (replaced by DB persistence in production migrations) ─────

_SIMULATIONS: dict[str, dict[str, Any]] = {}


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _new_sim(payload: SimulationCreate) -> dict[str, Any]:
    return {
        "id": str(uuid.uuid4()),
        "goal_id": payload.goal_id,
        "label": payload.label,
        "status": "pending",
        "config": payload.config.model_dump(),
        "result": None,
        "error": None,
        "created_at": _now(),
        "started_at": None,
        "completed_at": None,
    }


# ── Background runner ─────────────────────────────────────────────────────────


async def _run_simulation(sim_id: str) -> None:
    """Execute a simulation asynchronously.

    In v3 this drives the executor pipeline.  The in-memory stub is
    replaced by real domain logic when the executor is wired up.
    """
    import asyncio

    sim = _SIMULATIONS.get(sim_id)
    if sim is None:
        return

    sim["status"] = "running"
    sim["started_at"] = _now()

    try:
        config = sim["config"]
        steps_count: int = config.get("steps", 10)
        seed: int | None = config.get("seed")

        import random

        rng = random.Random(seed)

        steps: list[dict[str, Any]] = []
        for i in range(steps_count):
            await asyncio.sleep(0)  # yield control — never block the event loop
            steps.append(
                {
                    "step": i,
                    "state": {"tick": i, "value": rng.random()},
                    "reward": rng.gauss(0.0, 1.0),
                    "done": i == steps_count - 1,
                }
            )

        sim["status"] = "completed"
        sim["completed_at"] = _now()
        sim["result"] = {"steps": steps, "total_steps": steps_count}

    except Exception as exc:  # pragma: no cover
        sim["status"] = "failed"
        sim["error"] = str(exc)
        sim["completed_at"] = _now()


# ── Endpoints ─────────────────────────────────────────────────────────────────


@router.post(
    "",
    response_model=SimulationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create and enqueue a simulation",
)
async def create_simulation(
    payload: SimulationCreate,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> SimulationResponse:
    """Create a new simulation run and immediately enqueue it."""
    sim = _new_sim(payload)
    _SIMULATIONS[sim["id"]] = sim
    background_tasks.add_task(_run_simulation, sim["id"])
    return SimulationResponse(**sim)


@router.get(
    "",
    response_model=list[SimulationResponse],
    summary="List simulations for a goal",
)
async def list_simulations(
    goal_id: str | None = Query(None, description="Filter by goal ID"),
    status_filter: str | None = Query(None, alias="status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[SimulationResponse]:
    """Return all simulations, optionally filtered by goal_id or status."""
    results = list(_SIMULATIONS.values())
    if goal_id:
        results = [s for s in results if s["goal_id"] == goal_id]
    if status_filter:
        results = [s for s in results if s["status"] == status_filter]
    results.sort(key=lambda s: s["created_at"], reverse=True)
    return [SimulationResponse(**s) for s in results[skip : skip + limit]]


@router.get(
    "/scenarios",
    response_model=list[ScenarioInfo],
    summary="List available simulation scenarios",
)
async def list_scenarios(
    user_id: str = Depends(get_current_user_id),
) -> list[ScenarioInfo]:
    """Return the catalogue of named scenarios the engine supports."""
    return [
        ScenarioInfo(
            key="baseline",
            description="Default random-walk baseline scenario",
            default_steps=10,
            parameters={"noise_std": 0.1},
        ),
        ScenarioInfo(
            key="goal_pursuit",
            description="Goal-directed agent pursuing a target state",
            default_steps=50,
            parameters={"target_value": 1.0, "lr": 0.01},
        ),
        ScenarioInfo(
            key="adversarial",
            description="Two-agent adversarial game",
            default_steps=100,
            parameters={"aggression": 0.5},
        ),
    ]


@router.post(
    "/batch",
    response_model=list[SimulationResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create multiple simulations in one request",
)
async def create_simulation_batch(
    payloads: list[SimulationCreate],
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[SimulationResponse]:
    """Bulk-create up to 20 simulations."""
    if len(payloads) > 20:
        raise HTTPException(
            status_code=422, detail="Batch limit is 20 simulations per request"
        )
    results: list[SimulationResponse] = []
    for payload in payloads:
        sim = _new_sim(payload)
        _SIMULATIONS[sim["id"]] = sim
        background_tasks.add_task(_run_simulation, sim["id"])
        results.append(SimulationResponse(**sim))
    return results


@router.get(
    "/{simulation_id}",
    response_model=SimulationResponse,
    summary="Get simulation by ID",
)
async def get_simulation(
    simulation_id: str,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> SimulationResponse:
    """Retrieve a single simulation record."""
    sim = _SIMULATIONS.get(simulation_id)
    if sim is None:
        raise HTTPException(status_code=404, detail="Simulation not found")
    return SimulationResponse(**sim)


@router.post(
    "/{simulation_id}/run",
    response_model=SimulationResponse,
    summary="(Re-)run an existing simulation",
)
async def run_simulation(
    simulation_id: str,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> SimulationResponse:
    """Idempotently (re-)enqueue a simulation that is pending or failed."""
    sim = _SIMULATIONS.get(simulation_id)
    if sim is None:
        raise HTTPException(status_code=404, detail="Simulation not found")
    if sim["status"] == "running":
        raise HTTPException(status_code=409, detail="Simulation already running")
    sim["status"] = "pending"
    sim["result"] = None
    sim["error"] = None
    sim["started_at"] = None
    sim["completed_at"] = None
    background_tasks.add_task(_run_simulation, simulation_id)
    return SimulationResponse(**sim)


@router.post(
    "/{simulation_id}/cancel",
    response_model=SimulationResponse,
    summary="Cancel a running or pending simulation",
)
async def cancel_simulation(
    simulation_id: str,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> SimulationResponse:
    """Mark a simulation as cancelled."""
    sim = _SIMULATIONS.get(simulation_id)
    if sim is None:
        raise HTTPException(status_code=404, detail="Simulation not found")
    if sim["status"] in ("completed", "failed", "cancelled"):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot cancel simulation in state '{sim['status']}'",
        )
    sim["status"] = "cancelled"
    sim["completed_at"] = _now()
    return SimulationResponse(**sim)


@router.get(
    "/{simulation_id}/steps",
    response_model=SimulationStepResponse,
    summary="Retrieve step-level results",
)
async def get_simulation_steps(
    simulation_id: str,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> SimulationStepResponse:
    """Return per-step data once the simulation has completed."""
    sim = _SIMULATIONS.get(simulation_id)
    if sim is None:
        raise HTTPException(status_code=404, detail="Simulation not found")
    if sim["status"] != "completed":
        raise HTTPException(
            status_code=409,
            detail=f"Steps not available — simulation is '{sim['status']}'",
        )
    raw_steps: list[dict[str, Any]] = sim.get("result", {}).get("steps", [])
    return SimulationStepResponse(
        simulation_id=simulation_id,
        steps=[StepResult(**s) for s in raw_steps],
    )


@router.delete(
    "/{simulation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a simulation record",
)
async def delete_simulation(
    simulation_id: str,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Hard-delete a simulation record."""
    if simulation_id not in _SIMULATIONS:
        raise HTTPException(status_code=404, detail="Simulation not found")
    del _SIMULATIONS[simulation_id]
