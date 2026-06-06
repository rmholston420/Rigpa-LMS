"""GUTOE Engine — migrated from v2 gutoe_engine.py.

The engine coordinates pipeline execution, verification,
and synthesis of GUTOE computations.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from rigpa.core.config import settings
from rigpa.core.resilience import CircuitBreaker, retry, RetryPolicy

logger = logging.getLogger(__name__)


@dataclass
class GutoeContext:
    """Execution context for a single GUTOE computation."""

    run_id: uuid.UUID = field(default_factory=uuid.uuid4)
    axiom_set: str = "default"
    input_data: dict[str, Any] = field(default_factory=dict)
    intermediate: dict[str, Any] = field(default_factory=dict)
    output: Optional[dict[str, Any]] = None
    verified: bool = False
    error: Optional[str] = None


class GutoeEngine:
    """Orchestrates the GUTOE pipeline.

    Flow: axioms -> pipeline -> synthesizer -> verifier -> output.
    All stages are awaitable and wrapped with resilience.
    """

    def __init__(self) -> None:
        self._cb = CircuitBreaker(name="gutoe_engine", failure_threshold=3, reset_timeout=60.0)
        self._retry = RetryPolicy(max_attempts=2, base_delay=0.5)

    async def run(self, input_data: dict[str, Any], axiom_set: str = "default") -> GutoeContext:
        """Execute a full GUTOE run and return the populated context."""
        ctx = GutoeContext(input_data=input_data, axiom_set=axiom_set)
        logger.info("GUTOE run started: run_id=%s axiom_set=%s", ctx.run_id, axiom_set)
        try:
            ctx.intermediate = await self._apply_axioms(ctx)
            ctx.intermediate = await self._run_pipeline(ctx)
            ctx.output = await self._synthesize(ctx)
            ctx.verified = await self._verify(ctx)
        except Exception as exc:  # noqa: BLE001
            ctx.error = str(exc)
            logger.exception("GUTOE run failed: %s", exc)
        return ctx

    async def _apply_axioms(self, ctx: GutoeContext) -> dict[str, Any]:
        from rigpa.domains.gutoe.axioms import apply_axiom_set
        return await apply_axiom_set(ctx.axiom_set, ctx.input_data)

    async def _run_pipeline(self, ctx: GutoeContext) -> dict[str, Any]:
        from rigpa.domains.gutoe.pipeline import run_pipeline
        return await run_pipeline(ctx)

    async def _synthesize(self, ctx: GutoeContext) -> dict[str, Any]:
        from rigpa.domains.gutoe.synthesizer import synthesize
        return await synthesize(ctx)

    async def _verify(self, ctx: GutoeContext) -> bool:
        from rigpa.domains.gutoe.verifiers import verify
        return await verify(ctx)


# Module-level singleton
_engine: Optional[GutoeEngine] = None


def get_engine() -> GutoeEngine:
    """FastAPI dependency: return module-level GutoeEngine singleton."""
    global _engine
    if _engine is None:
        _engine = GutoeEngine()
    return _engine
