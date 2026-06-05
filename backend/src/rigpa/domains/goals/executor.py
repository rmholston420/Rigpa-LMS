"""
rigpa.domains.goals.executor — GoalExecutor.

Ports v2 tektos/goal_executor.py. EEG gate is a soft dependency:
provide eeg_hub=None (the default) and _check_eeg_gate() is a no-op.
"""
from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any, Dict, List, Optional

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.resilience.decorators import RetryConfig, TimeoutConfig, resilient
from rigpa.domains.goals.adapters import ADAPTER_REGISTRY, BaseAdapter, get_adapter
from rigpa.domains.goals.models import Goal, GoalStep
from rigpa.domains.goals.schemas import GoalStatus, StepResult

if TYPE_CHECKING:
    pass  # EEGHub imported lazily to avoid hard neurolink dependency

log = structlog.get_logger(__name__)


class GoalExecutor:
    """
    Drives execution of a single Goal through its ordered GoalStep list.

    Parameters
    ----------
    goal_id:
        UUID string of the Goal row.
    session:
        An active AsyncSession (caller manages lifetime).
    eeg_hub:
        Optional EEGHub instance.  When None, EEG gating is skipped.
    """

    def __init__(
        self,
        goal_id: str,
        session: AsyncSession,
        eeg_hub: Optional[Any] = None,
    ) -> None:
        self.goal_id = goal_id
        self.session = session
        self.eeg_hub = eeg_hub
        self._paused = asyncio.Event()
        self._paused.set()  # not paused initially
        self._cancelled = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def execute(self) -> None:
        """Run all pending steps in order."""
        from sqlalchemy import select

        result = await self.session.execute(
            select(Goal).where(Goal.id == self.goal_id)
        )
        goal: Optional[Goal] = result.scalars().first()
        if goal is None:
            log.error("goal_not_found", goal_id=self.goal_id)
            return

        goal.status = GoalStatus.running.value
        await self.session.flush()

        steps_result = await self.session.execute(
            select(GoalStep)
            .where(GoalStep.goal_id == self.goal_id)
            .order_by(GoalStep.step_number)
        )
        steps: List[GoalStep] = list(steps_result.scalars().all())

        for step in steps:
            if self._cancelled:
                break
            await self._paused.wait()  # blocks if paused

            await self._check_eeg_gate()
            await self._run_step(step)
            await self.session.flush()

        if not self._cancelled:
            goal.status = GoalStatus.completed.value
        else:
            goal.status = GoalStatus.failed.value
        await self.session.flush()
        log.info("goal_execution_finished", goal_id=self.goal_id, status=goal.status)

    def pause(self) -> None:
        self._paused.clear()
        log.info("goal_paused", goal_id=self.goal_id)

    def resume(self) -> None:
        self._paused.set()
        log.info("goal_resumed", goal_id=self.goal_id)

    def cancel(self) -> None:
        self._cancelled = True
        self._paused.set()  # unblock if waiting
        log.info("goal_cancelled", goal_id=self.goal_id)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _check_eeg_gate(self) -> None:
        """Skip EEG gate when eeg_hub is None (plugin not installed)."""
        if self.eeg_hub is None:
            return
        # Delegate to the hub; raises if quality threshold not met
        await self.eeg_hub.check_readiness()

    @resilient(
        retry=RetryConfig(max_attempts=3, backoff="exponential"),
        timeout=TimeoutConfig(seconds=120),
    )
    async def _run_step(self, step: GoalStep) -> None:
        step.status = "running"
        await self.session.flush()
        try:
            adapter: BaseAdapter = get_adapter(step.adapter_name)
            output = await adapter.run(step.input_json or {})
            step.status = "completed"
            step.output_json = output
        except Exception as exc:
            step.status = "failed"
            step.error_message = str(exc)
            log.error(
                "goal_step_failed",
                goal_id=self.goal_id,
                step=step.step_number,
                error=str(exc),
            )
            raise
