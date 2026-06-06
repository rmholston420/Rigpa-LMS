"""GUTOE domain router — migrated and merged from v2 gutoe_router.py.

All /gutoe/* endpoints are defined here.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from rigpa.domains.gutoe.axioms import Axiom, list_axioms, get_axiom
from rigpa.domains.gutoe.engine import GutoeContext, GutoeEngine, GutoeResult
from rigpa.domains.gutoe.synthesizer import GuoeSynthesizer
from rigpa.domains.gutoe.verifiers import verify_propositions

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/gutoe", tags=["gutoe"])

_engine = GutoeEngine()
_synthesizer = GuoeSynthesizer()


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class RunRequest(BaseModel):
    propositions: list[str] = Field(..., min_length=1)
    axiom_ids: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class VerifyRequest(BaseModel):
    propositions: list[str]
    axiom_ids: list[str] = Field(default_factory=list)


class AxiomOut(BaseModel):
    id: str
    name: str
    statement: str
    domain: str
    weight: float


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/health")
async def gutoe_health() -> dict[str, str]:
    return {"status": "ok", "domain": "gutoe"}


@router.get("/axioms", response_model=list[AxiomOut])
async def get_axioms() -> list[AxiomOut]:
    """List all registered GUTOE axioms."""
    return [AxiomOut(**vars(a)) for a in list_axioms()]


@router.get("/axioms/{axiom_id}", response_model=AxiomOut)
async def get_axiom_by_id(axiom_id: str) -> AxiomOut:
    try:
        axiom = get_axiom(axiom_id)
    except KeyError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Axiom '{axiom_id}' not found")
    return AxiomOut(**vars(axiom))


@router.post("/run", response_model=dict)
async def run_gutoe(body: RunRequest) -> dict[str, Any]:
    """Execute a full GUTOE evaluation run."""
    active_axioms: list[Axiom] = []
    if body.axiom_ids:
        for aid in body.axiom_ids:
            try:
                active_axioms.append(get_axiom(aid))
            except KeyError:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Unknown axiom id: {aid!r}",
                )

    ctx = GutoeContext(
        propositions=body.propositions,
        active_axioms=active_axioms,
        metadata=body.metadata,
    )
    result: GutoeResult = await _engine.run(ctx)
    synthesis = await _synthesizer.synthesize(result.verified, body.metadata)
    return {
        "run_id": result.run_id,
        "passed": result.passed,
        "synthesis": synthesis,
        "completed_at": result.completed_at.isoformat(),
    }


@router.post("/verify", response_model=list[dict])
async def verify(body: VerifyRequest) -> list[dict[str, Any]]:
    """Verify propositions without running the full engine."""
    axioms: list[Axiom] = []
    if body.axiom_ids:
        for aid in body.axiom_ids:
            try:
                axioms.append(get_axiom(aid))
            except KeyError:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Unknown axiom id: {aid!r}",
                )
    else:
        axioms = list_axioms()

    results = await verify_propositions(body.propositions, axioms)
    return [
        {
            "proposition": r.proposition,
            "axiom_id": r.axiom_id,
            "passed": r.passed,
            "score": r.score,
            "reason": r.reason,
        }
        for r in results
    ]


@router.post("/synthesize", response_model=dict)
async def synthesize_endpoint(body: RunRequest) -> dict[str, Any]:
    """Verify + synthesize in one call."""
    ctx = GutoeContext(propositions=body.propositions, metadata=body.metadata)
    result = await _engine.run(ctx)
    synthesis = await _synthesizer.synthesize(result.verified, body.metadata)
    return synthesis
