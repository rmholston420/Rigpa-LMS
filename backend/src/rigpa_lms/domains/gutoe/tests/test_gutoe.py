"""tests/test_gutoe.py — Unit tests for GUTOE domain."""
from __future__ import annotations

import pytest

from rigpa_lms.domains.gutoe.axioms import AXIOMS, get_axioms_for_domain
from rigpa_lms.domains.gutoe.verifiers import HypothesisVerifier, VerificationResult


# ── Axiom tests ──────────────────────────────────────────────────────────────────────────────────

def test_axioms_immutable() -> None:
    assert all(a.is_immutable for a in AXIOMS)


def test_get_axioms_for_domain_includes_meta() -> None:
    physics_axioms = get_axioms_for_domain("physics")
    domains = {a.domain for a in physics_axioms}
    assert "meta" in domains
    assert "physics" in domains


def test_all_axiom_ids_unique() -> None:
    ids = [a.id for a in AXIOMS]
    assert len(ids) == len(set(ids))


# ── Verifier tests ──────────────────────────────────────────────────────────────────────────────────────

class MockLLMClient:
    async def generate_text(self, prompt: str, **kwargs: object) -> str:
        import json
        return json.dumps({
            "score": 0.85,
            "is_falsified": False,
            "reasoning": "Consistent with axioms.",
            "contradictions": [],
            "supporting_evidence": ["Axiom A1 supports this"],
        })


@pytest.mark.asyncio
async def test_verifier_with_mock_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    # The import happens inside verify(), so patch the source module.
    import rigpa_lms.core.llm as llm_mod
    monkeypatch.setattr(llm_mod, "get_llm_client", lambda: MockLLMClient())

    verifier = HypothesisVerifier()
    result = await verifier.verify(
        "Information is fundamental",
        "All physical phenomena reduce to information processing.",
        "physics",
        ["Information is the fundamental substrate of reality."],
    )
    assert isinstance(result, VerificationResult)
    assert result.score == pytest.approx(0.85)
    assert not result.is_falsified
