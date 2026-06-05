"""goals/executor.py — GoalExecutor: drives step-by-step goal execution."""
from __future__ import annotations

import asyncio
import logging
import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.resilience.decorators import CircuitBreakerConfig, RetryConfig, TimeoutConfig, resilient
from rigpa.domains.goals.adapters import get_adapter
from rigpa.domains.goals.models import Goal, GoalStep
from rigpa.domains.goals.schemas import GoalStatus

if TYPE_CHECKING:
    pass

log = logging.getLogger(__name__)


class GoalExecutor:
    """Drives execution of a single Goal through its adapter sequence."""

    def __init__(
        self,
        goal: Goal,
        db: AsyncSession,
        eeg_hub: Any | None = None,
    ) -> None:
        self.goal = goal
        self.db = db
        self.eeg_hub = eeg_hub
        self._cancelled = False
        self._paused = asyncio.Event()
        self._paused.set()  # start unpaused

    async def execute(self) -> None:
        """Run all steps defined in goal.context_json[adapter_sequence]."""
        context = self.goal.context_json or {}
        adapter_sequence: list[str] = context.get("adapter_sequence", [])

        self.goal.status = GoalStatus.running.value
        await self.db.commit()

        for step_num, adapter_name in enumerate(adapter_sequence, start=1):
            if self._cancelled:
                break
            await self._paused.wait()

            eeg_ok = await self._check_eeg_gate()
            if not eeg_ok:
                log.warning("EEG gate blocked execution at step %d", step_num)

            step = GoalStep(
                id=uuid.uuid4(),
                goal_id=self.goal.id,
                step_number=step_num,
                adapter_name=adapter_name,
                status="running",
                input_json=context,
            )
            self.db.add(step)
            await self.db.commit()

            try:
                output = await self._run_step(adapter_name, context)
                step.status = "completed"
                step.output_json = output
            except Exception as exc:
                step.status = "failed"
                step.error_message = str(exc)
                self.goal.status = GoalStatus.failed.value
                await self.db.commit()
                return

            await self.db.commit()

        if not self._cancelled:
            self.goal.status = GoalStatus.completed.value
            await self.db.commit()

    @resilient(
        timeout=TimeoutConfig(seconds=60.0),
        retry=RetryConfig(max_attempts=3, backoff="exponential"),
        circuit_breaker=CircuitBreakerConfig(threshold=5, recovery_timeout=30.0),
    )
    async def _run_step(self, adapter_name: str, context: dict) -> dict:
        adapter = get_adapter(adapter_name)
        return await adapter.execute(context)

    async def _check_eeg_gate(self) -> bool:
        if self.eeg_hub is None:
            return True
        try:
            return await self.eeg_hub.is_focused()
        except Exception:
            return True

    def pause(self) -> None:
        self._paused.clear()

    def resume(self) -> None:
        self._paused.set()

    def cancel(self) -> None:
        self._cancelled = True
        self._paused.set()
