"""
rigpa.domains.goals.router — Goal execution API endpoints.
"""
from __future__ import annotations

import asyncio
import json
from typing import AsyncGenerator, List, Optional

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.database import get_session
from rigpa.core.security import get_current_user_id
from rigpa.domains.goals import schemas, service
from rigpa.domains.goals.supervisor import get_supervisor

router = APIRouter(prefix="/goals", tags=["goals"])


@router.post("", response_model=schemas.GoalResponse, status_code=201)
async def create_goal(
    payload: schemas.GoalCreate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.GoalResponse:
    return await service.create_goal(user_id, payload, db)


@router.get("", response_model=List[schemas.GoalResponse])
async def list_goals(
    status: Optional[str] = None,
    skip: int = 0,
    limit: int = 50,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> List[schemas.GoalResponse]:
    return await service.list_goals(user_id, db, status_filter=status, skip=skip, limit=limit)


@router.get("/{goal_id}", response_model=schemas.GoalResponse)
async def get_goal(
    goal_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.GoalResponse:
    return await service.get_goal(user_id, goal_id, db)


@router.post("/{goal_id}/execute", response_model=schemas.GoalResponse)
async def execute_goal(
    goal_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.GoalResponse:
    return await service.start_execution(user_id, goal_id, db)


@router.post("/{goal_id}/pause", response_model=schemas.GoalResponse)
async def pause_goal(
    goal_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.GoalResponse:
    get_supervisor().pause(goal_id)
    return await service.get_goal(user_id, goal_id, db)


@router.post("/{goal_id}/resume", response_model=schemas.GoalResponse)
async def resume_goal(
    goal_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.GoalResponse:
    get_supervisor().resume(goal_id)
    return await service.get_goal(user_id, goal_id, db)


@router.delete("/{goal_id}", status_code=204)
async def delete_goal(
    goal_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> None:
    await service.delete_goal(user_id, goal_id, db)


@router.get("/{goal_id}/steps", response_model=List[schemas.GoalStepResponse])
async def list_steps(
    goal_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> List[schemas.GoalStepResponse]:
    return await service.list_steps(user_id, goal_id, db)


@router.websocket("/{goal_id}/stream")
async def stream_goal(
    websocket: WebSocket,
    goal_id: str,
    db: AsyncSession = Depends(get_session),
) -> None:
    """Real-time execution streaming via WebSocket."""
    await websocket.accept()
    supervisor = get_supervisor()
    try:
        while supervisor.is_running(goal_id):
            await websocket.send_text(json.dumps({"goal_id": goal_id, "status": "running"}))
            await asyncio.sleep(1)
        await websocket.send_text(json.dumps({"goal_id": goal_id, "status": "done"}))
    except WebSocketDisconnect:
        pass
    finally:
        await websocket.close()
