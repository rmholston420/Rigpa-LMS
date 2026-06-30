"""
rigpa_lms.domains.magi.router — MAGI deliberation endpoints.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.core.database import get_session
from rigpa_lms.core.security import get_current_user_id
from rigpa_lms.domains.magi import schemas, service

router = APIRouter()


@router.post("/deliberate", response_model=schemas.MAGIDecisionResponse, status_code=201)
async def deliberate(
    payload: schemas.DeliberationRequest,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.MAGIDecisionResponse:
    svc = service.MAGIService(session)
    return await svc.deliberate_and_persist(payload.question, payload.context or {}, UUID(user_id))


@router.get("/deliberations/{deliberation_id}", response_model=schemas.MAGIDecisionResponse)
async def get_deliberation(
    deliberation_id: UUID,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.MAGIDecisionResponse:
    svc = service.MAGIService(session)
    return await svc.get_deliberation(deliberation_id)
