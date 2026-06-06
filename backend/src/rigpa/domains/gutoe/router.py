"""domains/gutoe/router.py — GUTOE FastAPI router."""
from __future__ import annotations

import uuid
from typing import Annotated, Any

import asyncio
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.auth.dependencies import get_current_user
from rigpa.core.database import get_session
from rigpa.domains.auth.schemas import UserResponse
from rigpa.domains.gutoe.axioms import AXIOMS
from rigpa.domains.gutoe.engine import GutoeEngine
from rigpa.domains.gutoe.pipeline import run_synthesis_pipeline
from rigpa.domains.gutoe.schemas import (
    AxiomResponse,
    HypothesisCreate,
    HypothesisResponse,
    SynthesisJobCreate,
    SynthesisJobResponse,
)

router = APIRouter()


# ── Dependencies ──────────────────────────────────────────────────────────────

def _engine(session: Annotated[AsyncSession, Depends(get_session)]) -> GutoeEngine:
    return GutoeEngine(session)


# ── Axioms ────────────────────────────────────────────────────────────────────

@router.get("/axioms", response_model=list[AxiomResponse])
async def list_axioms() -> list[AxiomResponse]:
    return [
        AxiomResponse(id=a.id, statement=a.statement, domain=a.domain, is_immutable=a.is_immutable)
        for a in AXIOMS
    ]


# ── Hypotheses ────────────────────────────────────────────────────────────────

@router.post("/hypotheses", response_model=HypothesisResponse, status_code=status.HTTP_201_CREATED)
async def create_hypothesis(
    payload: HypothesisCreate,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    engine: Annotated[GutoeEngine, Depends(_engine)],
) -> HypothesisResponse:
    return await engine.create_hypothesis(current_user.id, payload)


@router.get("/hypotheses", response_model=list[HypothesisResponse])
async def list_hypotheses(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    engine: Annotated[GutoeEngine, Depends(_engine)],
    domain: str | None = None,
) -> list[HypothesisResponse]:
    return await engine.list_hypotheses(current_user.id, domain)


@router.post("/hypotheses/{hypothesis_id}/verify", response_model=HypothesisResponse)
async def verify_hypothesis(
    hypothesis_id: uuid.UUID,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    engine: Annotated[GutoeEngine, Depends(_engine)],
) -> HypothesisResponse:
    return await engine.verify_hypothesis(hypothesis_id)


# ── Synthesis Jobs ────────────────────────────────────────────────────────────

@router.post("/synthesize", response_model=SynthesisJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_synthesis_job(
    payload: SynthesisJobCreate,
    background_tasks: BackgroundTasks,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    engine: Annotated[GutoeEngine, Depends(_engine)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SynthesisJobResponse:
    job = await engine.create_synthesis_job(current_user.id, payload)
    stages = [s.value for s in payload.stages]
    background_tasks.add_task(run_synthesis_pipeline, job.id, payload.question, stages, session)
    return job


@router.get("/synthesize/{job_id}", response_model=SynthesisJobResponse)
async def get_synthesis_job(
    job_id: uuid.UUID,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    engine: Annotated[GutoeEngine, Depends(_engine)],
) -> SynthesisJobResponse:
    return await engine.get_synthesis_job(job_id)


@router.get("/synthesize", response_model=list[SynthesisJobResponse])
async def list_synthesis_jobs(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    engine: Annotated[GutoeEngine, Depends(_engine)],
) -> list[SynthesisJobResponse]:
    return await engine.list_synthesis_jobs(current_user.id)
