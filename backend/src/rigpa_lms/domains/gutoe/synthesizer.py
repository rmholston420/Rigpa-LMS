"""GUTOE synthesizer — migrated from v2 gutoe_synthesizer.py.

Synthesizes verified propositions into a coherent output structure.
"""
from __future__ import annotations

from typing import Any

from rigpa_lms.domains.gutoe.verifiers import VerificationResult


class GuoeSynthesizer:
    """Aggregates verification results into a synthesis document."""

    async def synthesize(
        self,
        verified: list[VerificationResult],
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        passed = [v for v in verified if v.passed]
        failed = [v for v in verified if not v.passed]
        axiom_scores: dict[str, list[float]] = {}
        for v in verified:
            axiom_scores.setdefault(v.axiom_id, []).append(v.score)
        axiom_summary = {
            ax: sum(scores) / len(scores)
            for ax, scores in axiom_scores.items()
        }
        return {
            "total_checks": len(verified),
            "passed": len(passed),
            "failed": len(failed),
            "overall_score": sum(v.score for v in verified) / max(len(verified), 1),
            "axiom_scores": axiom_summary,
            "coherent": len(failed) == 0,
            "metadata": metadata or {},
        }
