"""
rigpa_lms.domains.goals.supervisor — VSM supervisor for GoalExecutors.
"""
from __future__ import annotations

import asyncio
from typing import Any, Optional

import structlog

log = structlog.get_logger(__name__)


class GoalSupervisor:
    """Singleton supervisor that tracks running GoalExecutor tasks."""

    def __init__(self) -> None:
        self._queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._executors: dict[str, Any] = {}
        self._tasks: dict[str, asyncio.Task] = {}

    async def submit(
        self,
        goal_id: str,
        executor_or_coro: Any,
        ctx_or_none: Any = None,
        _deprecated_ctx: Any = None,
    ) -> None:
        """Submit a goal for background execution.

        Two call signatures are supported:

        1. ``submit(goal_id, executor, ctx)``
           executor must expose ``.run(ctx) -> Awaitable``.

        2. ``submit(goal_id, coro)``
           executor_or_coro is a coroutine or awaitable directly.
        """
        if goal_id in self._tasks and not self._tasks[goal_id].done():
            log.warning("goal_already_running", goal_id=goal_id)
            return

        # Determine which signature was used
        import inspect
        if inspect.iscoroutine(executor_or_coro) or inspect.iscoroutinefunction(executor_or_coro):
            # Signature 2: raw coroutine / coroutine function
            if inspect.iscoroutinefunction(executor_or_coro):
                coro = executor_or_coro()
            else:
                coro = executor_or_coro
            task = asyncio.create_task(coro, name=f"goal-{goal_id}")
        else:
            # Signature 1: executor + context
            executor = executor_or_coro
            ctx = ctx_or_none
            self._executors[goal_id] = executor
            task = asyncio.create_task(
                executor.run(ctx),
                name=f"goal-{goal_id}",
            )

        self._tasks[goal_id] = task
        await self._queue.put({"event": "submitted", "goal_id": goal_id})
        log.info("goal_submitted", goal_id=goal_id)
        task.add_done_callback(lambda t: self._on_done(goal_id, t))

    def _on_done(self, goal_id: str, task: asyncio.Task) -> None:
        exc = task.exception() if not task.cancelled() else None
        if exc:
            log.error("goal_task_exception", goal_id=goal_id, error=str(exc))
        self._executors.pop(goal_id, None)
        self._tasks.pop(goal_id, None)

    def pause(self, goal_id: str) -> bool:
        executor = self._executors.get(goal_id)
        if executor and hasattr(executor, "pause"):
            executor.pause()
            return True
        return False

    def resume(self, goal_id: str) -> bool:
        executor = self._executors.get(goal_id)
        if executor and hasattr(executor, "resume"):
            executor.resume()
            return True
        return False

    def cancel(self, goal_id: str) -> bool:
        executor = self._executors.get(goal_id)
        if executor and hasattr(executor, "cancel"):
            executor.cancel()
        task = self._tasks.get(goal_id)
        if task:
            task.cancel()
        return executor is not None

    def is_running(self, goal_id: str) -> bool:
        task = self._tasks.get(goal_id)
        return task is not None and not task.done()

    def active_goal_ids(self) -> list[str]:
        return [gid for gid, t in self._tasks.items() if not t.done()]


_supervisor: Optional[GoalSupervisor] = None


def get_supervisor() -> GoalSupervisor:
    global _supervisor
    if _supervisor is None:
        _supervisor = GoalSupervisor()
    return _supervisor
