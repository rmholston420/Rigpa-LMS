"""goals/service.py — Business logic for goals domain."""
import uuid
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.domains.goals.models import Goal, GoalStep
from rigpa.domains.goals.schemas import (
    GoalCreate,
    GoalResponse,
    GoalStatus,
    GoalStepResponse,
    GoalUpdate,
)
from rigpa.domains.goals.supervisor import get_supervisor


async def create_goal(
    db: AsyncSession,
    user_id: uuid.UUID,
    data: GoalCreate,
) -> GoalResponse:
    goal = Goal(
        id=uuid.uuid4(),
        user_id=user_id,
        title=data.title,
        description=data.description,
        priority=data.priority,
        context_json=data.context.model_dump() if data.context else None,
    )
    db.add(goal)
    await db.commit()
    await db.refresh(goal)
    return GoalResponse.model_validate(goal)


async def list_goals(
    db: AsyncSession,
    user_id: uuid.UUID,
    status_filter: Optional[GoalStatus] = None,
    skip: int = 0,
    limit: int = 20,
) -> list[GoalResponse]:
    q = select(Goal).where(Goal.user_id == user_id)
    if status_filter:
        q = q.where(Goal.status == status_filter.value)
    q = q.order_by(Goal.created_at.desc()).offset(skip).limit(limit)
    result = await db.execute(q)
    return [GoalResponse.model_validate(g) for g in result.scalars().all()]


async def get_goal(
    db: AsyncSession,
    goal_id: uuid.UUID,
    user_id: uuid.UUID,
) -> GoalResponse:
    result = await db.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    obj = result.scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")
    return GoalResponse.model_validate(obj)


async def execute_goal(
    db: AsyncSession,
    goal_id: uuid.UUID,
    user_id: uuid.UUID,
) -> GoalResponse:
    result = await db.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    goal = result.scalar_one_or_none()
    if not goal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")
    supervisor = get_supervisor()
    await supervisor.start_goal(goal, db)
    return GoalResponse.model_validate(goal)


async def pause_goal(
    db: AsyncSession,
    goal_id: uuid.UUID,
    user_id: uuid.UUID,
) -> GoalResponse:
    result = await db.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    goal = result.scalar_one_or_none()
    if not goal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")
    get_supervisor().pause_goal(goal_id)
    goal.status = GoalStatus.paused.value
    await db.commit()
    await db.refresh(goal)
    return GoalResponse.model_validate(goal)


async def resume_goal(
    db: AsyncSession,
    goal_id: uuid.UUID,
    user_id: uuid.UUID,
) -> GoalResponse:
    result = await db.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    goal = result.scalar_one_or_none()
    if not goal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")
    get_supervisor().resume_goal(goal_id)
    goal.status = GoalStatus.running.value
    await db.commit()
    await db.refresh(goal)
    return GoalResponse.model_validate(goal)


async def delete_goal(
    db: AsyncSession,
    goal_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    result = await db.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    goal = result.scalar_one_or_none()
    if not goal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")
    get_supervisor().cancel_goal(goal_id)
    await db.delete(goal)
    await db.commit()


async def list_steps(
    db: AsyncSession,
    goal_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[GoalStepResponse]:
    result = await db.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")
    steps_result = await db.execute(
        select(GoalStep)
        .where(GoalStep.goal_id == goal_id)
        .order_by(GoalStep.step_number)
    )
    return [GoalStepResponse.model_validate(s) for s in steps_result.scalars().all()]
