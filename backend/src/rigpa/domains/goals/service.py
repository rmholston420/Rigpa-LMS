"""
rigpa.domains.goals.service — Goal CRUD and execution orchestration.

All write paths call ``session.commit()`` so that subsequent requests on a
different session (including the in-memory SQLite test DB) see the committed
row immediately.
"""
from __future__ import annotations

from typing import List, Optional

import structlog
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.domains.goals.executor import GoalExecutor
from rigpa.domains.goals.models import Goal, GoalStep
from rigpa.domains.goals.schemas import (
    GoalCreate,
    GoalResponse,
    GoalStatus,
    GoalStepResponse,
    GoalUpdate,
)
from rigpa.domains.goals.supervisor import get_supervisor

log = structlog.get_logger(__name__)


async def create_goal(
    user_id: str,
    payload: GoalCreate,
    session: AsyncSession,
) -> GoalResponse:
    goal = Goal(user_id=user_id, **payload.model_dump())
    session.add(goal)
    await session.flush()
    await session.commit()
    await session.refresh(goal)
    log.info("goal_created", goal_id=goal.id, user_id=user_id)
    return GoalResponse.model_validate(goal)


async def list_goals(
    user_id: str,
    session: AsyncSession,
    status_filter: Optional[str] = None,
    skip: int = 0,
    limit: int = 50,
) -> List[GoalResponse]:
    q = select(Goal).where(Goal.user_id == user_id)
    if status_filter:
        q = q.where(Goal.status == status_filter)
    q = q.order_by(Goal.created_at.desc()).offset(skip).limit(limit)
    result = await session.execute(q)
    return [GoalResponse.model_validate(r) for r in result.scalars().all()]


async def get_goal(
    user_id: str,
    goal_id: str,
    session: AsyncSession,
) -> GoalResponse:
    result = await session.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    goal = result.scalars().first()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found.")
    return GoalResponse.model_validate(goal)


async def update_goal(
    user_id: str,
    goal_id: str,
    payload: GoalUpdate,
    session: AsyncSession,
) -> GoalResponse:
    result = await session.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    goal = result.scalars().first()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(goal, k, v)
    await session.flush()
    await session.commit()
    await session.refresh(goal)
    return GoalResponse.model_validate(goal)


async def delete_goal(
    user_id: str,
    goal_id: str,
    session: AsyncSession,
) -> None:
    supervisor = get_supervisor()
    supervisor.cancel(goal_id)

    result = await session.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    goal = result.scalars().first()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found.")
    await session.delete(goal)
    await session.commit()


async def start_execution(
    user_id: str,
    goal_id: str,
    session: AsyncSession,
) -> GoalResponse:
    result = await session.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    goal = result.scalars().first()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found.")
    if goal.status == GoalStatus.running.value:
        raise HTTPException(status_code=409, detail="Goal is already running.")

    executor = GoalExecutor(goal_id=goal_id, session=session)
    supervisor = get_supervisor()
    await supervisor.submit(goal_id, executor)
    goal.status = GoalStatus.running.value
    await session.flush()
    await session.commit()
    await session.refresh(goal)
    return GoalResponse.model_validate(goal)


async def pause_goal(
    user_id: str,
    goal_id: str,
    session: AsyncSession,
) -> GoalResponse:
    result = await session.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    goal = result.scalars().first()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found.")
    goal.status = GoalStatus.paused.value
    await session.flush()
    await session.commit()
    await session.refresh(goal)
    return GoalResponse.model_validate(goal)


async def resume_goal(
    user_id: str,
    goal_id: str,
    session: AsyncSession,
) -> GoalResponse:
    result = await session.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    goal = result.scalars().first()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found.")
    if goal.status != GoalStatus.paused.value:
        raise HTTPException(status_code=409, detail="Goal is not paused.")
    goal.status = GoalStatus.pending.value
    await session.flush()
    await session.commit()
    await session.refresh(goal)
    return GoalResponse.model_validate(goal)


async def list_steps(
    user_id: str,
    goal_id: str,
    session: AsyncSession,
) -> List[GoalStepResponse]:
    # Verify ownership
    result = await session.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    if not result.scalars().first():
        raise HTTPException(status_code=404, detail="Goal not found.")

    steps_result = await session.execute(
        select(GoalStep)
        .where(GoalStep.goal_id == goal_id)
        .order_by(GoalStep.step_number)
    )
    return [GoalStepResponse.model_validate(s) for s in steps_result.scalars().all()]
