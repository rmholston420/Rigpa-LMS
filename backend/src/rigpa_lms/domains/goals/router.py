"""Goals domain router — full CRUD + simulation sub-router.

NOTE: no prefix here — v1_router mounts this at prefix='/goals'.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.core.auth.dependencies import get_current_user
from rigpa_lms.core.database import get_session
from rigpa_lms.domains.goals import service
from rigpa_lms.domains.goals.schemas import (
    GoalCreate,
    GoalResponse,
    GoalStepResponse,
)
from rigpa_lms.domains.goals.simulation import router as simulation_router

router = APIRouter(tags=["goals"], redirect_slashes=False)

# Mount simulation sub-router at /simulations (relative to /goals)
router.include_router(simulation_router, prefix="/simulations")


# ---------------------------------------------------------------------------
# CRUD endpoints
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=GoalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create goal",
)
async def create_goal(
    payload: GoalCreate,
    current_user=Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> GoalResponse:
    return await service.create_goal(
        user_id=str(current_user.id),
        payload=payload,
        session=session,
    )


@router.get(
    "",
    response_model=List[GoalResponse],
    summary="List goals",
)
async def list_goals(
    status_filter: Optional[str] = None,
    skip: int = 0,
    limit: int = 50,
    current_user=Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> List[GoalResponse]:
    return await service.list_goals(
        user_id=str(current_user.id),
        session=session,
        status_filter=status_filter,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{goal_id}",
    response_model=GoalResponse,
    summary="Get goal",
)
async def get_goal(
    goal_id: str,
    current_user=Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> GoalResponse:
    return await service.get_goal(
        user_id=str(current_user.id),
        goal_id=goal_id,
        session=session,
    )


@router.delete(
    "/{goal_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete goal",
)
async def delete_goal(
    goal_id: str,
    current_user=Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.delete_goal(
        user_id=str(current_user.id),
        goal_id=goal_id,
        session=session,
    )


@router.get(
    "/{goal_id}/steps",
    response_model=List[GoalStepResponse],
    summary="List goal steps",
)
async def list_steps(
    goal_id: str,
    current_user=Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> List[GoalStepResponse]:
    return await service.list_steps(
        user_id=str(current_user.id),
        goal_id=goal_id,
        session=session,
    )


@router.post(
    "/{goal_id}/execute",
    response_model=GoalResponse,
    summary="Execute goal",
)
async def execute_goal(
    goal_id: str,
    current_user=Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> GoalResponse:
    return await service.start_execution(
        user_id=str(current_user.id),
        goal_id=goal_id,
        session=session,
    )


@router.post(
    "/{goal_id}/pause",
    response_model=GoalResponse,
    summary="Pause goal",
)
async def pause_goal(
    goal_id: str,
    current_user=Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> GoalResponse:
    return await service.pause_goal(
        user_id=str(current_user.id),
        goal_id=goal_id,
        session=session,
    )


@router.post(
    "/{goal_id}/resume",
    response_model=GoalResponse,
    summary="Resume goal",
)
async def resume_goal(
    goal_id: str,
    current_user=Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> GoalResponse:
    return await service.resume_goal(
        user_id=str(current_user.id),
        goal_id=goal_id,
        session=session,
    )
