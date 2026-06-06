"""domains/dashboard/router.py — Dashboard FastAPI router."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.auth.dependencies import get_current_user
from rigpa.core.database import get_session
from rigpa.domains.auth.schemas import UserResponse
from rigpa.domains.dashboard.schemas import DashboardPayload
from rigpa.domains.dashboard.service import DashboardService

router = APIRouter()


@router.get("", response_model=DashboardPayload)
async def get_dashboard(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DashboardPayload:
    svc = DashboardService(session)
    return await svc.get_dashboard(current_user.id)
