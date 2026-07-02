"""
rigpa.domains.gnosis.router — Deep research pipeline endpoints.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.database import get_session
from rigpa.core.security import get_current_user_id
from rigpa.domains.gnosis import schemas, service

router = APIRouter()


@router.post("/research", response_model=schemas.ResearchJobResponse, status_code=202)
async def start_research(
    payload: schemas.ResearchRequest,
    request: Request,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.ResearchJobResponse:
    # Capture the caller's raw bearer here — the background research task
    # runs outside the request lifecycle and cannot read the header later.
    # The token is threaded into the knowsys SEARCH arm (Option A).
    auth = request.headers.get("authorization")
    token = auth[7:] if auth and auth.lower().startswith("bearer ") else None
    embedding_service = getattr(request.app.state, "embedding_service", None)
    return await service.start_research(
        payload,
        UUID(user_id),
        session,
        auth_token=token,
        embedding_service=embedding_service,
    )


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
