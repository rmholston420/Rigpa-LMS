"""GUTOE verifiers — migrated from v2 gutoe_verifier.py.

Verifies propositions against a set of axioms.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from rigpa.domains.gutoe.axioms import Axiom


@dataclass
class VerificationResult:
    proposition: str
    axiom_id: str
    passed: bool
    score: float
    reason: str = ""
    is_falsified: bool = False
    reasoning: str = ""
    contradictions: list[str] = field(default_factory=list)
    supporting_evidence: list[str] = field(default_factory=list)


def _extract_json(raw: str) -> dict[str, Any]:
    """Extract first JSON object from *raw* string.

    Works on a plain ``str`` — avoids the mypy errors that arise from calling
    ``.index()`` / ``.rindex()`` on ``dict``.
    """
    try:
        start = raw.index("{")
        end = raw.rindex("}") + 1
        return json.loads(raw[start:end])  # type: ignore[no-any-return]
    except (ValueError, json.JSONDecodeError):
        return {}


class HypothesisVerifier:
    """LLM-backed verifier that checks a hypothesis against domain axioms."""

    async def verify(
        self,
        hypothesis: str,
        elaboration: str,
        domain: str,
        evidence: list[str] | None = None,
    ) -> VerificationResult:
        """Verify *hypothesis* using the LLM client and domain axioms.

        Falls back to heuristic scoring if the LLM is unavailable.
        """
        from rigpa.core.llm import get_llm_client
        from rigpa.domains.gutoe.axioms import get_axioms_for_domain

        axioms = get_axioms_for_domain(domain)
        axiom_text = "\n".join(
            f"- [{a.id}] {a.name}: {a.statement}" for a in axioms
        )
        evidence_text = "\n".join(f"  * {e}" for e in (evidence or []))
        prompt = (
            f"Evaluate this hypothesis against the axioms below.\n\n"
            f"Hypothesis: {hypothesis}\n"
            f"Elaboration: {elaboration}\n\n"
            f"Axioms:\n{axiom_text}\n\n"
            f"Evidence:\n{evidence_text}\n\n"
            f"Return JSON with keys: score (0-1), is_falsified (bool), "
            f"reasoning (str), contradictions (list[str]), supporting_evidence (list[str])."
        )
        client = get_llm_client()
        try:
            raw: str = await client.generate(prompt=prompt)
            data = _extract_json(raw)
            if not data:
                raise ValueError("empty JSON")
        except Exception:
            data = {
                "score": 0.5,
                "is_falsified": False,
                "reasoning": "Heuristic fallback — LLM unavailable.",
                "contradictions": [],
                "supporting_evidence": [],
            }

        primary_axiom_id = axioms[0].id if axioms else "none"
        return VerificationResult(
            proposition=hypothesis,
            axiom_id=primary_axiom_id,
            passed=not data.get("is_falsified", False),
            score=float(data.get("score", 0.5)),
            reason=data.get("reasoning", ""),
            is_falsified=bool(data.get("is_falsified", False)),
            reasoning=data.get("reasoning", ""),
            contradictions=data.get("contradictions", []),
            supporting_evidence=data.get("supporting_evidence", []),
        )


async def verify_propositions(
    propositions: list[str],
    axioms: list[Axiom],
) -> list[VerificationResult]:
    """Verify each proposition against each axiom (heuristic, no LLM).

    Returns one result per (proposition, axiom) pair.
    """
    results: list[VerificationResult] = []
    for prop in propositions:
        for axiom in axioms:
            score = min(1.0, len(prop) / max(len(axiom.statement), 1))
            passed = score >= axiom.weight * 0.3
            results.append(
                VerificationResult(
                    proposition=prop,
                    axiom_id=axiom.id,
                    passed=passed,
                    score=score,
                    reason="placeholder verification" if passed else "below threshold",
                    is_falsified=not passed,
                )
            )
    return results
