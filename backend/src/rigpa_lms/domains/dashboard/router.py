"""
rigpa_lms.domains.dashboard.router — Unified dashboard endpoint.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.core.database import get_session
from rigpa_lms.core.security import get_current_user_id
from rigpa_lms.domains.dashboard import schemas, service

router = APIRouter()


@router.get("", response_model=schemas.DashboardPayload)
async def get_dashboard(
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.DashboardPayload:
    svc = service.DashboardService(session)
    return await svc.get_dashboard(uuid.UUID(user_id))
