"""goals/router.py — FastAPI router for goals domain (REST + WebSocket)."""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.auth.dependencies import get_current_user
from rigpa.core.database import get_session
from rigpa.domains.goals import service
from rigpa.domains.goals.schemas import (
    GoalCreate,
    GoalResponse,
    GoalStatus,
    GoalStepResponse,
    GoalUpdate,
)

router = APIRouter()


@router.post("", response_model=GoalResponse, status_code=201)
async def create_goal(
    data: GoalCreate,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> GoalResponse:
    return await service.create_goal(db, uuid.UUID(current_user["sub"]), data)


@router.get("", response_model=list[GoalResponse])
async def list_goals(
    status: Optional[GoalStatus] = None,
    skip: int = 0,
    limit: int = 20,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> list[GoalResponse]:
    return await service.list_goals(db, uuid.UUID(current_user["sub"]), status, skip, limit)


@router.get("/{goal_id}", response_model=GoalResponse)
async def get_goal(
    goal_id: uuid.UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> GoalResponse:
    return await service.get_goal(db, goal_id, uuid.UUID(current_user["sub"]))


@router.post("/{goal_id}/execute", response_model=GoalResponse)
async def execute_goal(
    goal_id: uuid.UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> GoalResponse:
    return await service.execute_goal(db, goal_id, uuid.UUID(current_user["sub"]))


@router.post("/{goal_id}/pause", response_model=GoalResponse)
async def pause_goal(
    goal_id: uuid.UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> GoalResponse:
    return await service.pause_goal(db, goal_id, uuid.UUID(current_user["sub"]))


@router.post("/{goal_id}/resume", response_model=GoalResponse)
async def resume_goal(
    goal_id: uuid.UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> GoalResponse:
    return await service.resume_goal(db, goal_id, uuid.UUID(current_user["sub"]))


@router.delete("/{goal_id}", status_code=204)
async def delete_goal(
    goal_id: uuid.UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> None:
    await service.delete_goal(db, goal_id, uuid.UUID(current_user["sub"]))


@router.get("/{goal_id}/steps", response_model=list[GoalStepResponse])
async def list_steps(
    goal_id: uuid.UUID,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> list[GoalStepResponse]:
    return await service.list_steps(db, goal_id, uuid.UUID(current_user["sub"]))


@router.websocket("/{goal_id}/stream")
async def stream_goal(
    goal_id: uuid.UUID,
    websocket: WebSocket,
) -> None:
    """Real-time execution streaming via WebSocket."""
    await websocket.accept()
    try:
        from rigpa.domains.goals.supervisor import get_supervisor
        import asyncio, json
        supervisor = get_supervisor()
        while supervisor.is_running(goal_id):
            await websocket.send_text(json.dumps({"goal_id": str(goal_id), "status": "running"}))
            await asyncio.sleep(1.0)
        await websocket.send_text(json.dumps({"goal_id": str(goal_id), "status": "done"}))
    except WebSocketDisconnect:
        pass
