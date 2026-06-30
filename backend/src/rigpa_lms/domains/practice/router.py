"""
rigpa_lms.domains.practice.router — Buddhist practice session & arc endpoints.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.core.database import get_session
from rigpa_lms.core.security import get_current_user_id
from rigpa_lms.domains.practice import schemas, service

router = APIRouter()


@router.post("/sessions", response_model=schemas.PracticeSessionResponse, status_code=201)
async def create_session(
    payload: schemas.PracticeSessionCreate,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.PracticeSessionResponse:
    return await service.create_session(payload, UUID(user_id), session)


@router.get("/sessions", response_model=list[schemas.PracticeSessionResponse])
async def list_sessions(
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[schemas.PracticeSessionResponse]:
    return await service.list_sessions(UUID(user_id), session)


@router.get("/sessions/{session_id}", response_model=schemas.PracticeSessionResponse)
async def get_session_by_id(
    session_id: UUID,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.PracticeSessionResponse:
    return await service.get_session(session_id, UUID(user_id), session)


@router.patch("/sessions/{session_id}", response_model=schemas.PracticeSessionResponse)
async def update_session(
    session_id: UUID,
    payload: schemas.PracticeSessionUpdate,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.PracticeSessionResponse:
    return await service.update_session(session_id, payload, UUID(user_id), session)


@router.post("/arcs", response_model=schemas.PracticeArcResponse, status_code=201)
async def create_arc(
    payload: schemas.PracticeArcCreate,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.PracticeArcResponse:
    return await service.create_arc(payload, UUID(user_id), session)


@router.get("/arcs", response_model=list[schemas.PracticeArcResponse])
async def list_arcs(
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[schemas.PracticeArcResponse]:
    return await service.list_arcs(UUID(user_id), session)


@router.get("/stats", response_model=schemas.PracticeStats)
async def get_stats(
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.PracticeStats:
    return await service.get_stats(UUID(user_id), session)
