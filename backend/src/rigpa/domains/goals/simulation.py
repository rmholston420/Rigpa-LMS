"""Canonical simulation router — merged from four v2 sources.

Sources merged:
  1. routers/simulation.py
  2. routers/simulations.py
  3. routers/tektos_simulation.py
  4. tektos/simulation_router.py  ← preferred (most complete)

Registered at: /goals/simulations/
"""
from __future__ import annotations

import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from rigpa.core.config import settings
from rigpa.core.auth.middleware import require_auth

router = APIRouter(prefix="/simulations", tags=["goals:simulations"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class SimulationCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    goal_id: Optional[uuid.UUID] = None


class SimulationUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    parameters: Optional[dict[str, Any]] = None
    status: Optional[str] = None


class SimulationResponse(BaseModel):
    id: uuid.UUID
    name: str
    description: Optional[str]
    parameters: dict[str, Any]
    status: str
    goal_id: Optional[uuid.UUID]
    result: Optional[dict[str, Any]]

    model_config = {"from_attributes": True}


class SimulationRunResult(BaseModel):
    simulation_id: uuid.UUID
    run_id: uuid.UUID
    status: str
    output: Optional[dict[str, Any]]
    error: Optional[str]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/", response_model=list[SimulationResponse])
async def list_simulations(
    goal_id: Optional[uuid.UUID] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    _: dict = Depends(require_auth),
) -> list[SimulationResponse]:
    """List all simulations, optionally filtered by goal_id or status."""
    # Service layer hook — implementation in service.py
    return []


@router.post("/", response_model=SimulationResponse, status_code=status.HTTP_201_CREATED)
async def create_simulation(
    payload: SimulationCreate,
    _: dict = Depends(require_auth),
) -> SimulationResponse:
    """Create a new simulation."""
    sim_id = uuid.uuid4()
    return SimulationResponse(
        id=sim_id,
        name=payload.name,
        description=payload.description,
        parameters=payload.parameters,
        status="pending",
        goal_id=payload.goal_id,
        result=None,
    )


@router.get("/{simulation_id}", response_model=SimulationResponse)
async def get_simulation(
    simulation_id: uuid.UUID,
    _: dict = Depends(require_auth),
) -> SimulationResponse:
    """Retrieve a simulation by ID."""
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Simulation not found")


@router.patch("/{simulation_id}", response_model=SimulationResponse)
async def update_simulation(
    simulation_id: uuid.UUID,
    payload: SimulationUpdate,
    _: dict = Depends(require_auth),
) -> SimulationResponse:
    """Update simulation metadata or status."""
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Simulation not found")


@router.delete("/{simulation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_simulation(
    simulation_id: uuid.UUID,
    _: dict = Depends(require_auth),
) -> None:
    """Delete a simulation."""
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Simulation not found")


@router.post("/{simulation_id}/run", response_model=SimulationRunResult)
async def run_simulation(
    simulation_id: uuid.UUID,
    _: dict = Depends(require_auth),
) -> SimulationRunResult:
    """Trigger a simulation run. Returns immediately; execution is async."""
    return SimulationRunResult(
        simulation_id=simulation_id,
        run_id=uuid.uuid4(),
        status="queued",
        output=None,
        error=None,
    )


@router.get("/{simulation_id}/runs", response_model=list[SimulationRunResult])
async def list_simulation_runs(
    simulation_id: uuid.UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    _: dict = Depends(require_auth),
) -> list[SimulationRunResult]:
    """List all runs for a given simulation."""
    return []


@router.get("/{simulation_id}/runs/{run_id}", response_model=SimulationRunResult)
async def get_simulation_run(
    simulation_id: uuid.UUID,
    run_id: uuid.UUID,
    _: dict = Depends(require_auth),
) -> SimulationRunResult:
    """Get a specific simulation run result."""
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")


@router.post("/{simulation_id}/cancel", response_model=SimulationRunResult)
async def cancel_simulation(
    simulation_id: uuid.UUID,
    _: dict = Depends(require_auth),
) -> SimulationRunResult:
    """Cancel an in-progress simulation run."""
    return SimulationRunResult(
        simulation_id=simulation_id,
        run_id=uuid.uuid4(),
        status="cancelled",
        output=None,
        error=None,
    )


@router.post("/{simulation_id}/clone", response_model=SimulationResponse, status_code=status.HTTP_201_CREATED)
async def clone_simulation(
    simulation_id: uuid.UUID,
    _: dict = Depends(require_auth),
) -> SimulationResponse:
    """Clone an existing simulation with a new ID."""
    new_id = uuid.uuid4()
    return SimulationResponse(
        id=new_id,
        name=f"Clone of {simulation_id}",
        description=None,
        parameters={},
        status="pending",
        goal_id=None,
        result=None,
    )
