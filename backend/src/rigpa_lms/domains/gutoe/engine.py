"""GUTOE engine — migrated from v2 gutoe_engine.py.

Orchestrates axiom evaluation, pipeline execution, and synthesis.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from rigpa_lms.domains.gutoe.axioms import Axiom, list_axioms
from rigpa_lms.domains.gutoe.verifiers import VerificationResult, verify_propositions

logger = logging.getLogger(__name__)


@dataclass
class GutoeContext:
    run_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    propositions: list[str] = field(default_factory=list)
    active_axioms: list[Axiom] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class GutoeResult:
    run_id: str
    verified: list[VerificationResult]
    synthesis: dict[str, Any]
    passed: bool
    completed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class GutoeEngine:
    """Evaluates propositions against GUTOE axioms."""

    def __init__(self, axioms: list[Axiom] | None = None) -> None:
        self._axioms = axioms or list_axioms()

    async def run(self, ctx: GutoeContext) -> GutoeResult:
        logger.info("GUTOE run %s: %d propositions", ctx.run_id, len(ctx.propositions))
        verified = await verify_propositions(ctx.propositions, ctx.active_axioms or self._axioms)
        passed = all(v.passed for v in verified)
        synthesis: dict[str, Any] = {
            "total": len(verified),
            "passed": sum(1 for v in verified if v.passed),
            "failed": sum(1 for v in verified if not v.passed),
            "score": sum(v.score for v in verified) / max(len(verified), 1),
        }
        return GutoeResult(run_id=ctx.run_id, verified=verified, synthesis=synthesis, passed=passed)
