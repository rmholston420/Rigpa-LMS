"""GUTOE pipeline — migrated from v2 gutoe_pipeline.py.

Pipeline of steps executed sequentially with context passing.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class PipelineState:
    data: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    step_outputs: dict[str, Any] = field(default_factory=dict)


class PipelineStep(ABC):
    name: str = "base_step"

    @abstractmethod
    async def process(self, state: PipelineState) -> PipelineState: ...


class GuoePipeline:
    """Executes an ordered list of PipelineStep instances."""

    def __init__(self, steps: list[PipelineStep]) -> None:
        self._steps = steps

    async def run(self, initial: dict[str, Any] | None = None) -> PipelineState:
        state = PipelineState(data=initial or {})
        for step in self._steps:
            logger.debug("Pipeline step: %s", step.name)
            try:
                state = await step.process(state)
                state.step_outputs[step.name] = {"ok": True}
            except Exception as exc:
                logger.exception("Pipeline step '%s' failed", step.name)
                state.errors.append(f"{step.name}: {exc}")
                state.step_outputs[step.name] = {"ok": False, "error": str(exc)}
        return state
