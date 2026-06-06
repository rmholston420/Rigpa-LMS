"""
rigpa.domains.goals.service — Goal CRUD and execution orchestration.
"""
from __future__ import annotations

import asyncio
from typing import List, Optional

import structlog
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rigpa.domains.goals.executor import ExecutionContext, get_executor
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


async def _run_and_persist(
    goal_id: str,
    ctx: ExecutionContext,
    session_factory: async_sessionmaker,
) -> None:
    """Background task: run executor, write steps + final status to DB."""
    executor = get_executor()
    result = await executor.run(ctx)

    async with session_factory() as bg_session:
        db_result = await bg_session.execute(
            select(Goal).where(Goal.id == goal_id)
        )
        goal = db_result.scalars().first()
        if not goal:
            log.warning("goal_missing_on_completion", goal_id=goal_id)
            return

        if result.success:
            goal.status = GoalStatus.completed.value
            goal.result_json = result.output
            # Write a single completion step
            step = GoalStep(
                goal_id=goal_id,
                step_number=1,
                title="Execution complete",
                description=str(result.output),
                status="completed",
            )
            bg_session.add(step)
            log.info("goal_completed", goal_id=goal_id)
        else:
            goal.status = GoalStatus.failed.value
            goal.result_json = {"error": result.error}
            step = GoalStep(
                goal_id=goal_id,
                step_number=1,
                title="Execution failed",
                description=str(result.error),
                status="failed",
            )
            bg_session.add(step)
            log.error("goal_failed", goal_id=goal_id, error=result.error)

        await bg_session.flush()
        await bg_session.commit()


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

    ctx = ExecutionContext(
        task_id=str(goal_id),
        payload={"user_id": user_id, "goal_id": str(goal_id)},
    )

    # Get the session factory from the bound engine so the background
    # task can open its own connection after the request completes.
    from rigpa.core.database import get_session_factory
    session_factory = get_session_factory()

    supervisor = get_supervisor()
    await supervisor.submit(
        goal_id,
        _run_and_persist(goal_id, ctx, session_factory),
    )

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
