"""
rigpa.domains.goals.router — Goal execution engine endpoints.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.database import get_session
from rigpa.core.security import get_current_user_id
from rigpa.domains.goals import schemas, service
from rigpa.domains.goals.simulation import router as simulation_router

router = APIRouter()

# ── Simulation sub-router ────────────────────────────────────────────────────
router.include_router(
    simulation_router,
    prefix="/simulations",
    tags=["simulations"],
)


# ── Goal CRUD & lifecycle ────────────────────────────────────────────────────


@router.post("", response_model=schemas.GoalResponse, status_code=201)
async def create_goal(
    payload: schemas.GoalCreate,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.GoalResponse:
    return await service.create_goal(str(user_id), payload, session)


@router.get("", response_model=list[schemas.GoalResponse])
async def list_goals(
    status: str | None = None,
    skip: int = 0,
    limit: int = 20,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[schemas.GoalResponse]:
    return await service.list_goals(
        str(user_id), session, status_filter=status, skip=skip, limit=limit
    )


@router.get("/{goal_id}", response_model=schemas.GoalResponse)
async def get_goal(
    goal_id: UUID,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.GoalResponse:
    return await service.get_goal(str(user_id), str(goal_id), session)


@router.post("/{goal_id}/execute", response_model=schemas.GoalResponse)
async def execute_goal(
    goal_id: UUID,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.GoalResponse:
    return await service.start_execution(str(user_id), str(goal_id), session)


@router.post("/{goal_id}/pause", response_model=schemas.GoalResponse)
async def pause_goal(
    goal_id: UUID,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.GoalResponse:
    return await service.pause_goal(str(user_id), str(goal_id), session)


@router.post("/{goal_id}/resume", response_model=schemas.GoalResponse)
async def resume_goal(
    goal_id: UUID,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.GoalResponse:
    return await service.resume_goal(str(user_id), str(goal_id), session)


@router.delete("/{goal_id}", status_code=204)
async def delete_goal(
    goal_id: UUID,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.delete_goal(str(user_id), str(goal_id), session)


@router.get("/{goal_id}/steps", response_model=list[schemas.GoalStepResponse])
async def list_steps(
    goal_id: UUID,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[schemas.GoalStepResponse]:
    return await service.list_steps(str(user_id), str(goal_id), session)


@router.websocket("/{goal_id}/stream")
async def stream_goal(
    websocket: WebSocket,
    goal_id: UUID,
) -> None:
    await websocket.accept()
    try:
        await service.stream_goal_events(goal_id, websocket)
    except WebSocketDisconnect:
        pass
