"""
rigpa.domains.gutoe.router — Grand Unified Theory Engine endpoints.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.database import get_session
from rigpa.core.security import get_current_user_id
from rigpa.domains.gutoe import schemas
from rigpa.domains.gutoe.engine import GutoeEngine

router = APIRouter()


@router.get("/axioms", response_model=list[schemas.AxiomResponse])
async def list_axioms(domain: str | None = None) -> list[schemas.AxiomResponse]:
    engine = GutoeEngine()
    return engine.get_axioms(domain)


@router.post("/hypotheses", response_model=schemas.HypothesisResponse, status_code=201)
async def create_hypothesis(
    payload: schemas.HypothesisCreate,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.HypothesisResponse:
    engine = GutoeEngine(session)
    return await engine.create_hypothesis(payload, UUID(user_id))


@router.get("/hypotheses", response_model=list[schemas.HypothesisResponse])
async def list_hypotheses(
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[schemas.HypothesisResponse]:
    engine = GutoeEngine(session)
    return await engine.list_hypotheses(UUID(user_id))


@router.post("/hypotheses/{hypothesis_id}/verify", response_model=schemas.VerificationResponse)
async def verify_hypothesis(
    hypothesis_id: UUID,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.VerificationResponse:
    engine = GutoeEngine(session)
    return await engine.verify_hypothesis(hypothesis_id, UUID(user_id))


@router.post("/synthesize", response_model=schemas.SynthesisJobResponse, status_code=202)
async def start_synthesis(
    payload: schemas.SynthesisRequest,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.SynthesisJobResponse:
    engine = GutoeEngine(session)
    return await engine.start_synthesis(payload, UUID(user_id), background_tasks)


@router.get("/synthesize/{job_id}", response_model=schemas.SynthesisJobResponse)
async def get_synthesis(
    job_id: UUID,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.SynthesisJobResponse:
    engine = GutoeEngine(session)
    return await engine.get_synthesis(job_id, UUID(user_id))


@router.get("/synthesize", response_model=list[schemas.SynthesisJobResponse])
async def list_syntheses(
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[schemas.SynthesisJobResponse]:
    engine = GutoeEngine(session)
    return await engine.list_syntheses(UUID(user_id))
