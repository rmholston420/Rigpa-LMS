"""domains/gutoe/verifiers.py — Hypothesis verification / falsification logic."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from rigpa.core.llm import get_llm_client

logger = logging.getLogger(__name__)


@dataclass
class VerificationResult:
    score: float                    # 0.0 – 1.0
    is_falsified: bool
    reasoning: str
    contradictions: list[str] = field(default_factory=list)
    supporting_evidence: list[str] = field(default_factory=list)


class HypothesisVerifier:
    """LLM-backed verifier that checks a hypothesis against the axiom set."""

    async def verify(
        self,
        hypothesis_title: str,
        hypothesis_description: str,
        domain: str,
        axiom_statements: list[str],
    ) -> VerificationResult:
        llm = get_llm_client()

        axiom_text = "\n".join(f"- {a}" for a in axiom_statements)
        prompt = (
            f"You are a rigorous scientific verifier.\n\n"
            f"Axioms for domain '{domain}':\n{axiom_text}\n\n"
            f"Hypothesis: {hypothesis_title}\n{hypothesis_description}\n\n"
            "Rate the hypothesis on a scale 0.0 (falsified) to 1.0 (strongly supported). "
            "Return JSON: {\"score\": float, \"is_falsified\": bool, \"reasoning\": str, "
            "\"contradictions\": [str], \"supporting_evidence\": [str]}"
        )

        try:
            raw = await llm.generate(prompt)
            import json
            data = json.loads(raw)
            return VerificationResult(
                score=float(data.get("score", 0.5)),
                is_falsified=bool(data.get("is_falsified", False)),
                reasoning=data.get("reasoning", ""),
                contradictions=data.get("contradictions", []),
                supporting_evidence=data.get("supporting_evidence", []),
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Verifier LLM call failed: %s", exc)
            return VerificationResult(
                score=0.5,
                is_falsified=False,
                reasoning=f"Verification unavailable: {exc}",
            )
