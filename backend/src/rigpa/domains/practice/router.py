"""
rigpa.domains.practice.router — Buddhist practice API endpoints.
"""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.database import get_session
from rigpa.core.security import get_current_user_id
from rigpa.domains.practice import schemas, service

router = APIRouter(prefix="/practice", tags=["practice"])


@router.post("/sessions", response_model=schemas.PracticeSessionResponse, status_code=201)
async def create_session(
    payload: schemas.PracticeSessionCreate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.PracticeSessionResponse:
    return await service.create_session(user_id, payload, db)


@router.get("/sessions", response_model=List[schemas.PracticeSessionResponse])
async def list_sessions(
    skip: int = 0,
    limit: int = 50,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> List[schemas.PracticeSessionResponse]:
    return await service.list_sessions(user_id, db, skip=skip, limit=limit)


@router.get("/sessions/{session_id}", response_model=schemas.PracticeSessionResponse)
async def get_session(
    session_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.PracticeSessionResponse:
    return await service.get_session(user_id, session_id, db)


@router.patch("/sessions/{session_id}", response_model=schemas.PracticeSessionResponse)
async def update_session(
    session_id: str,
    payload: schemas.PracticeSessionUpdate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.PracticeSessionResponse:
    return await service.update_session(user_id, session_id, payload, db)


@router.post("/arcs", response_model=schemas.PracticeArcResponse, status_code=201)
async def create_arc(
    payload: schemas.PracticeArcCreate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.PracticeArcResponse:
    return await service.create_arc(user_id, payload, db)


@router.get("/arcs", response_model=List[schemas.PracticeArcResponse])
async def list_arcs(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> List[schemas.PracticeArcResponse]:
    return await service.list_arcs(user_id, db)


@router.get("/stats", response_model=schemas.PracticeStats)
async def get_stats(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.PracticeStats:
    return await service.get_stats(user_id, db)
