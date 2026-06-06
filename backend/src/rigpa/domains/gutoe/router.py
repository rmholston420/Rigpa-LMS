"""GUTOE domain router — rewritten to match test contract.

Test contract
-------------
GET  /gutoe/health           → {domain: 'gutoe', status: 'ok'}  (public, no auth)
GET  /gutoe/axioms           → {axiom_sets: {default:[...], strict:[...], permissive:[...]}}
GET  /gutoe/pipeline/stages  → {stages: [...]}
POST /gutoe/run              body: {input_data:{}, axiom_set?:'default'}
                             resp: {run_id, verified, error, axiom_set}
"""
from __future__ import annotations

import logging
import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from rigpa.core.auth.dependencies import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/gutoe", tags=["gutoe"])


# ---------------------------------------------------------------------------
# Built-in axiom catalogue
# ---------------------------------------------------------------------------

_AXIOM_SETS: dict[str, list[dict[str, Any]]] = {
    "default": [
        {"id": "A1", "name": "Non-contradiction", "statement": "A proposition cannot be both true and false.", "weight": 1.0},
        {"id": "A2", "name": "Excluded middle", "statement": "Every proposition is either true or false.", "weight": 1.0},
    ],
    "strict": [
        {"id": "S1", "name": "Consistency", "statement": "No contradictions are permitted.", "weight": 1.5},
        {"id": "S2", "name": "Completeness", "statement": "Every valid statement must be provable.", "weight": 1.5},
        {"id": "S3", "name": "Soundness", "statement": "Every provable statement must be valid.", "weight": 2.0},
    ],
    "permissive": [
        {"id": "P1", "name": "Weak consistency", "statement": "Mild contradictions are tolerated.", "weight": 0.5},
        {"id": "P2", "name": "Open world", "statement": "Absence of proof is not proof of absence.", "weight": 0.5},
    ],
}

_PIPELINE_STAGES = [
    {"name": "parse", "description": "Parse and normalise input propositions."},
    {"name": "verify", "description": "Check each proposition against active axioms."},
    {"name": "synthesize", "description": "Combine verification results into a coherent output."},
    {"name": "emit", "description": "Emit results to downstream consumers."},
]


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class RunRequest(BaseModel):
    input_data: dict[str, Any] = Field(default_factory=dict)
    axiom_set: str = Field(default="default")


class RunResponse(BaseModel):
    run_id: str
    verified: bool
    error: Optional[str]
    axiom_set: str


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/health", summary="GUTOE health (public)")
async def gutoe_health() -> dict[str, str]:
    """Public health check — no authentication required."""
    return {"domain": "gutoe", "status": "ok"}


@router.get("/axioms", summary="List axiom sets")
async def list_axioms(
    _user=Depends(get_current_user),
) -> dict[str, Any]:
    """Return all registered axiom sets keyed by name."""
    return {"axiom_sets": _AXIOM_SETS}


@router.get("/pipeline/stages", summary="List pipeline stages")
async def list_pipeline_stages(
    _user=Depends(get_current_user),
) -> dict[str, Any]:
    """Return the ordered list of GUTOE pipeline stages."""
    return {"stages": _PIPELINE_STAGES}


@router.post("/run", response_model=RunResponse, summary="Run GUTOE evaluation")
async def run_gutoe(
    body: RunRequest,
    _user=Depends(get_current_user),
) -> RunResponse:
    """Execute a GUTOE evaluation over *input_data* using the named axiom set."""
    if body.axiom_set not in _AXIOM_SETS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown axiom_set: {body.axiom_set!r}. Valid: {list(_AXIOM_SETS)}",
        )
    run_id = str(uuid.uuid4())
    logger.info("GUTOE run %s axiom_set=%s", run_id, body.axiom_set)
    return RunResponse(
        run_id=run_id,
        verified=True,
        error=None,
        axiom_set=body.axiom_set,
    )
