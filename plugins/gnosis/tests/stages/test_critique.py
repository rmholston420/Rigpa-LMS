"""Tests for the CRITIQUE stage (Slice 4.7).

Verifies the four acceptance assertions from ``phase-04-gnosis-plugin.md`` \u00a74.G:

1. Given a ``SynthesisOutput`` with 5 claims (all ``validated=True``)
   and a mocked LLM that recommends ``reject`` for 2 claims,
   ``post_critique_gate_passed=False`` (2/5 > 5%).
2. Given no rejections, ``post_critique_gate_passed=True``.
3. When :class:`LOGOSQueryService` returns an ``epistemic_humility``
   axiom, ``humility_caveat`` is non-``None``.
4. ``gnosis.research.stage_complete`` emitted with ``stage="CRITIQUE"``.

Plus:

* Post-critique gate re-evaluation on a 20-claim thread \u2014 no
  demotion \u2192 pass, one demotion \u2192 zero-tolerance floor doesn't apply
  at exactly 20 (matches Slice 4.6 arithmetic).
* Unknown recommendation strings are coerced to ``accept``.
* Structured-output fallback path returns a permissive report.
* ``failure_mode="critique_escalation"`` set on state delta when
  post-critique gate fails.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

import pytest

from rigpa.core.events import get_event_bus
from rigpa.core.llm import LLMMessage, LLMResponse, WorkloadHint, set_gateway
from rigpa.protocols.axioms.research import EPISTEMIC_HUMILITY
from rigpa.protocols.provenance import ProvenanceRecord

from rigpa_gnosis.pipeline.nodes.critique import (
    FAILURE_MODE_CRITIQUE_ESCALATION,
    CritiqueNodeError,
    ResearchCritiqueNode,
    run_critique,
)
from rigpa_gnosis.pipeline.schemas import (
    Claim,
    ClaimValidationResult,
    CritiqueNote,
    CritiqueReport,
    ResearchScope,
    SearchResult,
    SynthesisOutput,
    ValidationReport,
)
from rigpa_gnosis.pipeline.state import GnosisState
from rigpa_gnosis.services.events import CONFIDENCE_DELTA_TOPIC, STAGE_COMPLETE_TOPIC
from rigpa_gnosis.services.logos_query import UnknownAxiomError


# ---------------------------------------------------------------------------
# Fixtures / doubles
# ---------------------------------------------------------------------------


DEFAULT_SCOPE = ResearchScope(
    refined_query="What is rigpa in Dzogchen?",
    sub_questions=[
        "How does Dzogchen define rigpa?",
        "How is rigpa distinguished from sems?",
    ],
    domain_tags=["dzogchen"],
)


def _mk_provenance(url: str) -> ProvenanceRecord:
    return ProvenanceRecord(
        source_url=url,
        retrieval_timestamp=datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc),
        embedding_model_id="BAAI/bge-base-en-v1.5",
        confidence=0.9,
        trust_tier=3,
        license=None,
        commit_sha=None,
    )


def _mk_claim(idx: int, url: str, embedding: list[float] | None = None) -> Claim:
    return Claim(
        claim_id=f"claim-{idx}",
        text=f"Claim number {idx}.",
        provenance=_mk_provenance(url),
        claim_embedding=embedding or [0.1, 0.2, 0.3, 0.4],
        citation_index=idx,
    )


def _mk_validation(
    thread_id: str, claims: list[Claim]
) -> ValidationReport:
    """Build a happy-path ValidationReport where every claim passed."""
    results = [
        ClaimValidationResult(
            claim_id=c.claim_id,
            cosine_similarity=0.9,
            corroborating_sources=2,
            contradiction_score=0.1,
            validated=True,
            rejection_reason=None,
        )
        for c in claims
    ]
    return ValidationReport(
        thread_id=thread_id,
        total_claims=len(results),
        failed_claims=0,
        rejection_fraction=0.0,
        gate_passed=True,
        claim_results=results,
    )


def _mk_synthesis(thread_id: str, claims: list[Claim]) -> SynthesisOutput:
    urls = [c.provenance.source_url for c in claims]
    return SynthesisOutput(
        thread_id=thread_id,
        synthesis_prose="Aggregated synthesis prose.",
        claims=claims,
        citation_list=urls,
        synthesis_hash=SynthesisOutput.compute_hash(
            thread_id=thread_id,
            prose="Aggregated synthesis prose.",
            citations=urls,
        ),
    )


class FakeCritiqueGateway:
    """Records LLM calls and returns a canned critique JSON."""

    def __init__(
        self,
        *,
        payload: dict[str, Any] | None = None,
        raw_override: str | None = None,
    ) -> None:
        self._payload = payload if payload is not None else {
            "critique_notes": [],
            "humility_warranted": False,
        }
        self._raw = raw_override
        self.calls = 0

    async def chat(
        self,
        messages: list[LLMMessage],
        *,
        workload_hint: WorkloadHint = "batch",
        temperature: float = 0.0,
        max_output_tokens: int | None = None,
    ) -> LLMResponse:
        self.calls += 1
        del messages, temperature, max_output_tokens
        assert workload_hint == "batch", "CRITIQUE must use batch workload"
        body = self._raw if self._raw is not None else json.dumps(self._payload)
        return LLMResponse(
            content=body, model="fake-critique", finish_reason="stop"
        )


class FakeLOGOSHumilityOn:
    """LOGOSQueryService double that returns the humility caveat text."""

    def query_axiom(self, key: str) -> str:
        if key == "research.epistemic_humility":
            return EPISTEMIC_HUMILITY
        raise UnknownAxiomError(key)


class FakeLOGOSHumilityOff:
    """LOGOSQueryService double that treats humility as unregistered."""

    def query_axiom(self, key: str) -> str:
        raise UnknownAxiomError(key)


def _mk_state(
    *,
    n_claims: int,
    thread_id: str = "thread-critique",
) -> GnosisState:
    claims = [
        _mk_claim(i, f"https://example-{i}.com/doc")
        for i in range(1, n_claims + 1)
    ]
    synthesis = _mk_synthesis(thread_id, claims)
    validation = _mk_validation(thread_id, claims)
    sources = [
        SearchResult(
            result_id=f"r-{i}",
            source="open_web",
            url=f"https://example-{i}.com/doc",
            title=f"Result {i}",
            snippet=f"Snippet {i}",
            relevance_score=0.8,
            credibility_score=0.5,
            retrieved_at=datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc).isoformat(),
        )
        for i in range(1, n_claims + 1)
    ]
    return GnosisState(
        thread_id=thread_id,
        raw_query=DEFAULT_SCOPE.refined_query,
        scope=DEFAULT_SCOPE,
        all_sources=sources,
        synthesis=synthesis,
        validation=validation,
        current_stage="VALIDATE",
        error_log=[],
    )


def _reject_payload(claim_ids: list[str], *, humility: bool = False) -> dict[str, Any]:
    """Build a critique payload that rejects the given claim_ids."""
    return {
        "critique_notes": [
            {
                "claim_id": cid,
                "challenge_strength": 0.8,
                "counter_argument": f"Counter-argument for {cid}.",
                "recommendation": "reject",
            }
            for cid in claim_ids
        ],
        "humility_warranted": humility,
    }


@pytest.fixture(autouse=True)
def _reset_event_bus_and_gateway() -> Any:
    from rigpa.core.llm.gateway import LiteLLMGateway

    bus = get_event_bus()
    bus.clear()
    yield
    bus.clear()
    set_gateway(LiteLLMGateway())


# ---------------------------------------------------------------------------
# Spec assertions §4.G
# ---------------------------------------------------------------------------


class TestCritiqueAcceptance:
    async def test_1_two_rejects_in_five_fails_gate(self) -> None:
        """(1) 5 validated claims, LLM rejects 2 → post-critique gate fails.

        At n_claims=5 the zero-tolerance floor applies (5 < 20), so any
        demotion fails the gate. Two rejections definitely fails.
        """
        state = _mk_state(n_claims=5)
        claim_ids = [c.claim_id for c in state["synthesis"].claims]
        set_gateway(FakeCritiqueGateway(payload=_reject_payload(claim_ids[:2])))

        node = ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOff(), publish_event=False
        )
        delta = await node(state)
        report: CritiqueReport = delta["critique"]
        assert report.post_critique_gate_passed is False
        assert delta["failure_mode"] == FAILURE_MODE_CRITIQUE_ESCALATION
        # Validation was demoted on state.
        demoted: ValidationReport = delta["validation"]
        assert demoted.failed_claims == 2
        assert demoted.gate_passed is False

    async def test_2_no_rejects_passes(self) -> None:
        """(2) No rejections → gate stays green, failure_mode absent."""
        state = _mk_state(n_claims=5)
        set_gateway(
            FakeCritiqueGateway(
                payload={
                    "critique_notes": [
                        {
                            "claim_id": c.claim_id,
                            "challenge_strength": 0.2,
                            "counter_argument": "Weak challenge.",
                            "recommendation": "accept",
                        }
                        for c in state["synthesis"].claims
                    ],
                    "humility_warranted": False,
                }
            )
        )
        node = ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOff(), publish_event=False
        )
        delta = await node(state)
        report: CritiqueReport = delta["critique"]
        assert report.post_critique_gate_passed is True
        assert "failure_mode" not in delta
        # No demotion → validation left untouched on state delta.
        assert "validation" not in delta

    async def test_3_humility_caveat_populated(self) -> None:
        """(3) LOGOS returns epistemic_humility axiom → caveat is non-None."""
        state = _mk_state(n_claims=5)
        set_gateway(
            FakeCritiqueGateway(
                payload={"critique_notes": [], "humility_warranted": True}
            )
        )
        node = ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOn(), publish_event=False
        )
        delta = await node(state)
        report: CritiqueReport = delta["critique"]
        assert report.humility_caveat is not None
        assert "humility" in report.humility_caveat.lower()

    async def test_3b_humility_flag_false_no_caveat(self) -> None:
        """When the LLM does NOT set humility_warranted, no caveat is attached."""
        state = _mk_state(n_claims=5)
        set_gateway(
            FakeCritiqueGateway(
                payload={"critique_notes": [], "humility_warranted": False}
            )
        )
        node = ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOn(), publish_event=False
        )
        delta = await node(state)
        assert delta["critique"].humility_caveat is None

    async def test_4_stage_complete_emitted(self) -> None:
        """(4) gnosis.research.stage_complete emitted with stage=CRITIQUE."""
        received: list[Any] = []

        async def handler(event_type: str, payload: Any) -> None:
            del event_type
            received.append(payload)

        get_event_bus().subscribe(STAGE_COMPLETE_TOPIC, handler)

        state = _mk_state(n_claims=5)
        set_gateway(
            FakeCritiqueGateway(payload={"critique_notes": [], "humility_warranted": False})
        )
        await ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOff(), publish_event=True
        )(state)

        stage_envelopes = [e for e in received if e["stage"] == "CRITIQUE"]
        assert stage_envelopes, "expected CRITIQUE stage_complete envelope"
        env = stage_envelopes[0]
        assert env["status"] == "COMPLETE"
        assert env["result_count"] == 5


# ---------------------------------------------------------------------------
# Gate re-evaluation arithmetic
# ---------------------------------------------------------------------------


class TestPostCritiqueGate:
    async def test_20_claims_one_reject_stays_green(self) -> None:
        """20 claims + 1 reject → 1/20 = 5% NOT > 5% → gate passes.

        Matches Slice 4.6's arithmetic: strict-greater on the 5%
        threshold, zero-tolerance only strictly below 20.
        """
        state = _mk_state(n_claims=20)
        first_id = state["synthesis"].claims[0].claim_id
        set_gateway(FakeCritiqueGateway(payload=_reject_payload([first_id])))
        node = ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOff(), publish_event=False
        )
        delta = await node(state)
        assert delta["critique"].post_critique_gate_passed is True
        assert "failure_mode" not in delta

    async def test_20_claims_two_rejects_fails(self) -> None:
        """20 claims + 2 rejects → 2/20 = 10% > 5% → gate fails."""
        state = _mk_state(n_claims=20)
        ids = [c.claim_id for c in state["synthesis"].claims][:2]
        set_gateway(FakeCritiqueGateway(payload=_reject_payload(ids)))
        node = ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOff(), publish_event=False
        )
        delta = await node(state)
        assert delta["critique"].post_critique_gate_passed is False
        assert delta["failure_mode"] == FAILURE_MODE_CRITIQUE_ESCALATION

    async def test_confidence_delta_emitted_on_escalation(self) -> None:
        received: list[Any] = []

        async def handler(event_type: str, payload: Any) -> None:
            del event_type
            received.append(payload)

        get_event_bus().subscribe(CONFIDENCE_DELTA_TOPIC, handler)

        state = _mk_state(n_claims=20)
        ids = [c.claim_id for c in state["synthesis"].claims][:3]
        set_gateway(FakeCritiqueGateway(payload=_reject_payload(ids)))
        await ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOff(), publish_event=True
        )(state)

        assert received, "expected confidence.delta on escalation"
        env = received[0]
        assert env["gate_passed"] is False
        assert env["delta"] < 0.0
        assert env["failure_mode"] == FAILURE_MODE_CRITIQUE_ESCALATION

    async def test_stage_complete_skipped_on_escalation(self) -> None:
        """On post-critique fail, stage_complete for CRITIQUE stays quiet."""
        received: list[Any] = []

        async def handler(event_type: str, payload: Any) -> None:
            del event_type
            received.append(payload)

        get_event_bus().subscribe(STAGE_COMPLETE_TOPIC, handler)

        state = _mk_state(n_claims=20)
        ids = [c.claim_id for c in state["synthesis"].claims][:3]
        set_gateway(FakeCritiqueGateway(payload=_reject_payload(ids)))
        await ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOff(), publish_event=True
        )(state)

        assert not any(e.get("stage") == "CRITIQUE" for e in received)


# ---------------------------------------------------------------------------
# LLM output normalisation
# ---------------------------------------------------------------------------


class TestCritiqueNormalisation:
    async def test_unknown_recommendation_coerces_to_accept(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.WARNING)
        state = _mk_state(n_claims=3)
        first = state["synthesis"].claims[0].claim_id
        set_gateway(
            FakeCritiqueGateway(
                payload={
                    "critique_notes": [
                        {
                            "claim_id": first,
                            "challenge_strength": 0.5,
                            "counter_argument": "meh",
                            "recommendation": "explode",
                        }
                    ],
                    "humility_warranted": False,
                }
            )
        )
        node = ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOff(), publish_event=False
        )
        delta = await node(state)
        note = delta["critique"].critique_notes[0]
        assert note.claim_id == first
        assert note.recommendation == "accept"
        assert any(
            "unknown_recommendation" in rec.getMessage() for rec in caplog.records
        )

    async def test_missing_claims_default_to_accept(self) -> None:
        """LLM omits some claims → defaults filled in per-claim."""
        state = _mk_state(n_claims=5)
        first = state["synthesis"].claims[0].claim_id
        set_gateway(
            FakeCritiqueGateway(
                payload={
                    "critique_notes": [
                        {
                            "claim_id": first,
                            "challenge_strength": 0.7,
                            "counter_argument": "some counter",
                            "recommendation": "weaken",
                        }
                    ],
                    "humility_warranted": False,
                }
            )
        )
        node = ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOff(), publish_event=False
        )
        delta = await node(state)
        notes = delta["critique"].critique_notes
        assert len(notes) == 5
        # First one keeps LLM values.
        assert notes[0].recommendation == "weaken"
        assert notes[0].challenge_strength == pytest.approx(0.7)
        # Rest default to accept.
        for n in notes[1:]:
            assert n.recommendation == "accept"
            assert n.challenge_strength == 0.0

    async def test_challenge_strength_clamped(self) -> None:
        state = _mk_state(n_claims=1)
        first = state["synthesis"].claims[0].claim_id
        set_gateway(
            FakeCritiqueGateway(
                payload={
                    "critique_notes": [
                        {
                            "claim_id": first,
                            "challenge_strength": 5.0,  # out of range
                            "counter_argument": "",
                            "recommendation": "accept",
                        }
                    ],
                    "humility_warranted": False,
                }
            )
        )
        delta = await ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOff(), publish_event=False
        )(state)
        assert delta["critique"].critique_notes[0].challenge_strength == 1.0

    async def test_structured_output_fallback_permissive(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Un-parseable LLM output → permissive default (all accept, no humility)."""
        caplog.set_level(logging.WARNING)
        state = _mk_state(n_claims=3)
        set_gateway(FakeCritiqueGateway(raw_override="not json at all"))
        node = ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOff(), publish_event=False
        )
        delta = await node(state)
        report: CritiqueReport = delta["critique"]
        assert report.post_critique_gate_passed is True
        assert len(report.critique_notes) == 3
        assert all(n.recommendation == "accept" for n in report.critique_notes)
        assert any(
            "structured_output_failed" in rec.getMessage() for rec in caplog.records
        )


# ---------------------------------------------------------------------------
# Guardrails
# ---------------------------------------------------------------------------


class TestCritiqueGuardrails:
    async def test_missing_synthesis_raises(self) -> None:
        state = GnosisState(
            thread_id="t-1",
            raw_query="q",
            scope=DEFAULT_SCOPE,
            all_sources=[],
            current_stage="VALIDATE",
            error_log=[],
        )
        node = ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOff(), publish_event=False
        )
        with pytest.raises(CritiqueNodeError, match="SynthesisOutput"):
            await node(state)

    async def test_missing_validation_raises(self) -> None:
        thread_id = "t-2"
        claims = [_mk_claim(1, "https://ex.com/1")]
        synthesis = _mk_synthesis(thread_id, claims)
        state = GnosisState(
            thread_id=thread_id,
            raw_query="q",
            scope=DEFAULT_SCOPE,
            all_sources=[],
            synthesis=synthesis,
            current_stage="SYNTHESIZE",
            error_log=[],
        )
        node = ResearchCritiqueNode(
            logos=FakeLOGOSHumilityOff(), publish_event=False
        )
        with pytest.raises(CritiqueNodeError, match="ValidationReport"):
            await node(state)

    async def test_run_critique_shim(self) -> None:
        state = _mk_state(n_claims=5)
        set_gateway(
            FakeCritiqueGateway(
                payload={"critique_notes": [], "humility_warranted": False}
            )
        )
        delta = await run_critique(
            state, logos=FakeLOGOSHumilityOff(), publish_event=False
        )
        assert isinstance(delta["critique"], CritiqueReport)
        assert delta["current_stage"] == "CRITIQUE"

    def test_note_defaults(self) -> None:
        n = CritiqueNote(
            claim_id="c1",
            challenge_strength=0.5,
        )
        assert n.recommendation == "accept"
        assert n.counter_argument == ""
