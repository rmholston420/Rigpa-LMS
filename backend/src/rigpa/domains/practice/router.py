"""practice/router.py — FastAPI router for practice domain."""
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.auth.dependencies import get_current_user
from rigpa.core.database import get_session
from rigpa.domains.practice import service
from rigpa.domains.practice.schemas import (
    PracticeArcCreate,
    PracticeArcResponse,
    PracticeSessionCreate,
    PracticeSessionResponse,
    PracticeSessionUpdate,
    PracticeStats,
)

router = APIRouter()


@router.post("/sessions", response_model=PracticeSessionResponse, status_code=201)
async def create_session(
    data: PracticeSessionCreate,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> PracticeSessionResponse:
    return await service.create_session(db, uuid.UUID(current_user["sub"]), data)


@router.get("/sessions", response_model=list[PracticeSessionResponse])
async def list_sessions(
    skip: int = 0,
    limit: int = 20,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> list[PracticeSessionResponse]:
    return await service.list_sessions(db, uuid.UUID(current_user["sub"]), skip, limit)


@router.get("/sessions/{session_id}", response_model=PracticeSessionResponse)
async def get_session(
    session_id: uuid.UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> PracticeSessionResponse:
    return await service.get_session_by_id(db, session_id, uuid.UUID(current_user["sub"]))


@router.patch("/sessions/{session_id}", response_model=PracticeSessionResponse)
async def update_session(
    session_id: uuid.UUID,
    data: PracticeSessionUpdate,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> PracticeSessionResponse:
    return await service.update_session(db, session_id, uuid.UUID(current_user["sub"]), data)


@router.post("/arcs", response_model=PracticeArcResponse, status_code=201)
async def create_arc(
    data: PracticeArcCreate,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> PracticeArcResponse:
    return await service.create_arc(db, uuid.UUID(current_user["sub"]), data)


@router.get("/arcs", response_model=list[PracticeArcResponse])
async def list_arcs(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> list[PracticeArcResponse]:
    return await service.list_arcs(db, uuid.UUID(current_user["sub"]))


@router.get("/stats", response_model=PracticeStats)
async def get_stats(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> PracticeStats:
    return await service.get_stats(db, uuid.UUID(current_user["sub"]))
