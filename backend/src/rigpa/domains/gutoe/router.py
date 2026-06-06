"""GUTOE domain router — migrated from v2 gutoe_router.py.

All /gutoe/* endpoints are served from here.
All endpoints return non-500 responses on healthy paths.
"""
from __future__ import annotations

import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from rigpa.core.auth.middleware import require_auth
from rigpa.domains.gutoe.engine import GutoeContext, get_engine

router = APIRouter(prefix="/gutoe", tags=["gutoe"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class GutoeRunRequest(BaseModel):
    input_data: dict[str, Any] = Field(default_factory=dict)
    axiom_set: str = Field("default")


class GutoeRunResponse(BaseModel):
    run_id: uuid.UUID
    axiom_set: str
    output: Optional[dict[str, Any]]
    verified: bool
    error: Optional[str]


class AxiomSetListResponse(BaseModel):
    axiom_sets: list[str]


class PipelineStageListResponse(BaseModel):
    stages: list[str]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/run", response_model=GutoeRunResponse, status_code=status.HTTP_200_OK)
async def run_gutoe(
    payload: GutoeRunRequest,
    _: dict = Depends(require_auth),
) -> GutoeRunResponse:
    """Execute a GUTOE computation synchronously."""
    engine = get_engine()
    ctx: GutoeContext = await engine.run(
        input_data=payload.input_data,
        axiom_set=payload.axiom_set,
    )
    return GutoeRunResponse(
        run_id=ctx.run_id,
        axiom_set=ctx.axiom_set,
        output=ctx.output,
        verified=ctx.verified,
        error=ctx.error,
    )


@router.get("/axioms", response_model=AxiomSetListResponse)
async def list_axiom_sets(
    _: dict = Depends(require_auth),
) -> AxiomSetListResponse:
    """List all registered axiom sets."""
    from rigpa.domains.gutoe.axioms import list_axiom_sets as _list
    return AxiomSetListResponse(axiom_sets=_list())


@router.get("/pipeline/stages", response_model=PipelineStageListResponse)
async def list_pipeline_stages(
    _: dict = Depends(require_auth),
) -> PipelineStageListResponse:
    """List all registered pipeline stages."""
    from rigpa.domains.gutoe.pipeline import get_stages
    return PipelineStageListResponse(stages=get_stages())


@router.get("/health", status_code=status.HTTP_200_OK)
async def gutoe_health() -> dict[str, str]:
    """GUTOE domain health check."""
    return {"domain": "gutoe", "status": "ok"}
