"""
rigpa_lms.domains.gnosis.router — Deep research pipeline endpoints.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.core.database import get_session
from rigpa_lms.core.security import get_current_user_id
from rigpa_lms.domains.gnosis import schemas, service

router = APIRouter()


@router.post("/research", response_model=schemas.ResearchJobResponse, status_code=202)
async def start_research(
    payload: schemas.ResearchRequest,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.ResearchJobResponse:
    return await service.start_research(payload, UUID(user_id), session)


@router.get("/research/{job_id}", response_model=schemas.ResearchJobResponse)
async def get_research(
    job_id: UUID,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.ResearchJobResponse:
    return await service.get_research(job_id, UUID(user_id), session)


@router.websocket("/research/{job_id}/stream")
async def stream_research(
    websocket: WebSocket,
    job_id: UUID,
) -> None:
    await websocket.accept()
    try:
        await service.stream_research(job_id, websocket)
    except WebSocketDisconnect:
        pass
