"""
rigpa.domains.magi.router — MAGI council API endpoints.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.database import get_session
from rigpa.core.security import get_current_user_id
from rigpa.domains.magi import schemas
from rigpa.domains.magi.models import Deliberation
from rigpa.domains.magi.service import MAGIService

router = APIRouter(prefix="/magi", tags=["magi"])

_svc = MAGIService()


@router.post("/deliberate", response_model=schemas.DeliberationResponse, status_code=201)
async def deliberate(
    payload: schemas.DeliberateRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.DeliberationResponse:
    return await _svc.deliberate(
        question=payload.question,
        context=payload.context or {},
        user_id=user_id,
        session=db,
    )


@router.get("/deliberations/{deliberation_id}", response_model=schemas.DeliberationResponse)
async def get_deliberation(
    deliberation_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.DeliberationResponse:
    from fastapi import HTTPException
    result = await db.execute(
        select(Deliberation).where(
            Deliberation.id == deliberation_id,
            Deliberation.user_id == user_id,
        )
    )
    delib = result.scalars().first()
    if not delib:
        raise HTTPException(status_code=404, detail="Deliberation not found.")
    return schemas.DeliberationResponse.model_validate(delib)
