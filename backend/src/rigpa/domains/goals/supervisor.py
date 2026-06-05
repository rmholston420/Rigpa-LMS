"""goals/supervisor.py — VSM Supervisor manages active GoalExecutor instances."""
from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

log = logging.getLogger(__name__)


class GoalSupervisor:
    """Manages the lifecycle of running GoalExecutor tasks."""

    def __init__(self) -> None:
        self._executors: dict[uuid.UUID, Any] = {}
        self._tasks: dict[uuid.UUID, asyncio.Task] = {}
        self._queue: asyncio.Queue = asyncio.Queue()

    async def start_goal(
        self,
        goal: Any,
        db: AsyncSession,
        eeg_hub: Any | None = None,
    ) -> None:
        from rigpa.domains.goals.executor import GoalExecutor

        executor = GoalExecutor(goal=goal, db=db, eeg_hub=eeg_hub)
        self._executors[goal.id] = executor
        task = asyncio.create_task(
            self._run_with_supervision(goal.id, executor),
            name=f"goal-{goal.id}",
        )
        self._tasks[goal.id] = task
        await self._queue.put(goal.id)

    async def _run_with_supervision(
        self,
        goal_id: uuid.UUID,
        executor: Any,
    ) -> None:
        try:
            await executor.execute()
        except Exception as exc:
            log.error("Goal %s failed with unhandled exception: %s", goal_id, exc)
        finally:
            self._executors.pop(goal_id, None)
            self._tasks.pop(goal_id, None)

    def pause_goal(self, goal_id: uuid.UUID) -> bool:
        executor = self._executors.get(goal_id)
        if executor:
            executor.pause()
            return True
        return False

    def resume_goal(self, goal_id: uuid.UUID) -> bool:
        executor = self._executors.get(goal_id)
        if executor:
            executor.resume()
            return True
        return False

    def cancel_goal(self, goal_id: uuid.UUID) -> bool:
        executor = self._executors.get(goal_id)
        if executor:
            executor.cancel()
        task = self._tasks.get(goal_id)
        if task and not task.done():
            task.cancel()
        return bool(executor or task)

    def is_running(self, goal_id: uuid.UUID) -> bool:
        return goal_id in self._executors


_supervisor: GoalSupervisor | None = None


def get_supervisor() -> GoalSupervisor:
    global _supervisor
    if _supervisor is None:
        _supervisor = GoalSupervisor()
    return _supervisor
