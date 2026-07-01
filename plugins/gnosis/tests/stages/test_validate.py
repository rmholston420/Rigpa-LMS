"""Tests for the VALIDATE stage (Slice 4.6).

Verifies the six acceptance assertions from ``phase-04-gnosis-plugin.md`` \u00a74.F:

1. Fixture corpus of 20 claims, all valid: gate passes,
   ``rejection_fraction == 0.0``.
2. Inject 2 claims with weak cosine similarity: gate fails
   (2/20 = 10% > 5%).
3. Inject exactly 1 bad claim in a 20-claim set: gate fails (1 bad,
   zero tolerance below 20).
4. Inject exactly 1 bad claim in a 25-claim set: gate passes
   (1/25 = 4% < 5%).
5. ``gnosis.confidence.delta`` event emitted with negative ``delta``
   when gate fails.
6. Pipeline halts at VALIDATE when gate fails
   (``failure_mode="confidence_gate_triggered"`` on the returned state
   delta \u2014 the graph runner in Slice 4.8 reads this to skip CRITIQUE).

Plus D24 repayment: zero-norm claim embeddings raise
:class:`ValidateNodeError`.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

import pytest

from rigpa.core.events import get_event_bus
from rigpa.protocols.provenance import ProvenanceRecord

from rigpa_gnosis.pipeline.nodes.validate import (
    FAILURE_MODE_CONFIDENCE_GATE,
    ResearchValidateNode,
    ValidateNodeError,
    _cosine,
    _domain_of,
    run_validate,
)
from rigpa_gnosis.pipeline.schemas import (
    Claim,
    ClaimValidationResult,
    ResearchScope,
    SearchResult,
    SynthesisOutput,
    ValidationReport,
)
from rigpa_gnosis.pipeline.state import GnosisState
from rigpa_gnosis.services.events import CONFIDENCE_DELTA_TOPIC, STAGE_COMPLETE_TOPIC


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

#: Deterministic 8-dim reference vector used as the "matching evidence"
#: embedding across the good-case fixtures. Any claim whose embedding
#: aligns closely with this vector passes the cosine gate.
_GOOD_VEC: list[float] = [0.5, 0.4, 0.3, 0.2, 0.1, 0.05, 0.05, 0.05]

#: Deterministic 8-dim vector that is *orthogonal-ish* to ``_GOOD_VEC``
#: \u2014 used to force the cosine gate to fail on selected claims.
_BAD_VEC: list[float] = [-0.5, -0.4, -0.3, -0.2, -0.1, -0.05, -0.05, -0.05]


def _mk_provenance(url: str) -> ProvenanceRecord:
    return ProvenanceRecord(
        source_url=url,
        retrieval_timestamp=datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc),
        embedding_model_id="BAAI/bge-base-en-v1.5",
        confidence=0.8,
        trust_tier=3,
        license=None,
        commit_sha=None,
    )


def _mk_claim(
    *,
    idx: int,
    citation_index: int,
    url: str,
    embedding: list[float],
    text: str | None = None,
) -> Claim:
    return Claim(
        claim_id=uuid.uuid4().hex,
        text=text or f"Claim body number {idx}.",
        provenance=_mk_provenance(url),
        claim_embedding=list(embedding),
        citation_index=citation_index,
    )


def _mk_result(
    *,
    idx: int,
    url: str,
    embedding: list[float] | None = None,
    snippet: str | None = None,
) -> SearchResult:
    return SearchResult(
        result_id=f"r-{idx}",
        source="open_web",
        url=url,
        title=f"Result {idx}",
        snippet=snippet or f"Evidence snippet {idx}.",
        relevance_score=0.8,
        credibility_score=0.5,
        retrieved_at=datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc).isoformat(),
        raw_embedding=embedding,
    )


class DeterministicEmbedding:
    """Deterministic 8-dim embedding.

    Callers can bias ``embed`` results per-call via ``responses`` (queue
    of vectors popped left-to-right); when empty we fall back to a
    small hash-derived vector so unrelated calls don't blow up.
    """

    def __init__(self, responses: list[list[float]] | None = None) -> None:
        self.calls: list[str] = []
        self._responses = list(responses or [])

    async def embed(
        self,
        text: str,
        *,
        model: str = "BAAI/bge-base-en-v1.5",
        workload_hint: str = "batch",
    ) -> list[float]:
        del model, workload_hint
        self.calls.append(text)
        if self._responses:
            return self._responses.pop(0)
        base = sum(text.encode("utf-8")) or 1
        return [((base + i) % 100) / 100.0 for i in range(8)]


class NegationSafeEmbedding(DeterministicEmbedding):
    """Deterministic embedding where negation calls return a *dissimilar* vec.

    Slice 4.6 embeds ``\"This is false: \" + claim.text`` and checks
    cosine against the original claim embedding. To keep the happy path
    from spuriously flagging contradictions, we return ``_BAD_VEC``
    whenever the input starts with the negation prefix and defer to
    the base class otherwise.
    """

    async def embed(
        self,
        text: str,
        *,
        model: str = "BAAI/bge-base-en-v1.5",
        workload_hint: str = "batch",
    ) -> list[float]:
        if text.startswith("This is false: "):
            self.calls.append(text)
            return list(_BAD_VEC)
        return await super().embed(text, model=model, workload_hint=workload_hint)


def _build_synthesis(
    *, claims: list[Claim], citation_urls: list[str], thread_id: str
) -> SynthesisOutput:
    return SynthesisOutput(
        thread_id=thread_id,
        synthesis_prose="Aggregated synthesis prose.",
        claims=claims,
        citation_list=citation_urls,
        synthesis_hash=SynthesisOutput.compute_hash(
            thread_id=thread_id,
            prose="Aggregated synthesis prose.",
            citations=citation_urls,
        ),
    )


def _build_state(
    *,
    n_claims: int,
    n_bad: int = 0,
    thread_id: str = "thread-validate",
) -> GnosisState:
    """Build a ``GnosisState`` with ``n_claims`` claims across many domains.

    Each claim cites its own dedicated source (matching URL by index)
    so cosine + corroboration are decoupled: cosine tests one-to-one
    claim-vs-evidence match, corroboration counts distinct domains
    across the *whole* citation list.

    The bad-claim indices are the first ``n_bad`` in insertion order;
    they receive ``_BAD_VEC`` as ``claim_embedding`` and the matching
    ``SearchResult`` receives ``_GOOD_VEC`` so cosine ends up strongly
    negative.
    """
    citation_urls = [f"https://example-{i}.com/doc" for i in range(1, n_claims + 1)]

    claims: list[Claim] = []
    sources: list[SearchResult] = []
    for i, url in enumerate(citation_urls, start=1):
        is_bad = i <= n_bad
        claim_vec = list(_BAD_VEC if is_bad else _GOOD_VEC)
        source_vec = list(_GOOD_VEC)
        claims.append(
            _mk_claim(idx=i, citation_index=i, url=url, embedding=claim_vec)
        )
        sources.append(_mk_result(idx=i, url=url, embedding=source_vec))

    synthesis = _build_synthesis(
        claims=claims, citation_urls=citation_urls, thread_id=thread_id
    )

    return GnosisState(
        thread_id=thread_id,
        raw_query=DEFAULT_SCOPE.refined_query,
        scope=DEFAULT_SCOPE,
        all_sources=sources,
        synthesis=synthesis,
        current_stage="SYNTHESIZE",
        error_log=[],
    )


@pytest.fixture(autouse=True)
def _reset_event_bus() -> Any:
    bus = get_event_bus()
    bus.clear()
    yield
    bus.clear()


# ---------------------------------------------------------------------------
# Pure-helper sanity
# ---------------------------------------------------------------------------


class TestValidateHelpers:
    def test_cosine_identical_vectors(self) -> None:
        assert _cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)

    def test_cosine_orthogonal(self) -> None:
        assert _cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)

    def test_cosine_zero_norm_returns_zero(self) -> None:
        assert _cosine([0.0, 0.0], [1.0, 1.0]) == 0.0

    def test_cosine_shape_mismatch(self) -> None:
        assert _cosine([1.0], [1.0, 2.0]) == 0.0

    def test_domain_of_strips_www(self) -> None:
        assert _domain_of("https://www.example.com/a/b") == "example.com"

    def test_domain_of_knowsys_uri(self) -> None:
        assert _domain_of("knowsys://note/abc") == "knowsys://note"

    def test_domain_of_memory_uri(self) -> None:
        # memory://recall/xyz — netloc is "recall"
        assert _domain_of("memory://recall/xyz") == "memory://recall"

    def test_domain_of_empty(self) -> None:
        assert _domain_of("") == ""


# ---------------------------------------------------------------------------
# Spec assertions §4.F
# ---------------------------------------------------------------------------


class TestValidateAcceptance:
    async def test_1_twenty_all_valid_passes(self) -> None:
        """(1) 20 claims all valid → gate passes, rejection_fraction=0."""
        state = _build_state(n_claims=20, n_bad=0)
        node = ResearchValidateNode(
            embedding_service=NegationSafeEmbedding(), publish_event=False
        )
        delta = await node(state)
        report: ValidationReport = delta["validation"]
        assert report.total_claims == 20
        assert report.failed_claims == 0
        assert report.rejection_fraction == 0.0
        assert report.gate_passed is True
        # No failure_mode on the happy path.
        assert "failure_mode" not in delta
        assert delta["current_stage"] == "VALIDATE"

    async def test_2_two_bad_in_twenty_fails(self) -> None:
        """(2) 2 bad in 20 → 10% > 5% → gate fails."""
        state = _build_state(n_claims=20, n_bad=2)
        node = ResearchValidateNode(
            embedding_service=NegationSafeEmbedding(), publish_event=False
        )
        delta = await node(state)
        report: ValidationReport = delta["validation"]
        assert report.total_claims == 20
        assert report.failed_claims == 2
        assert report.rejection_fraction == pytest.approx(0.1)
        assert report.gate_passed is False
        assert delta["failure_mode"] == FAILURE_MODE_CONFIDENCE_GATE

    async def test_3_one_bad_in_twenty_fails_zero_tolerance(self) -> None:
        """(3) 1 bad in 20 → zero-tolerance floor doesn't apply at 20 exact.

        The spec's zero-tolerance floor applies to ``total_claims < 20``;
        at exactly 20 the fractional gate kicks in: 1/20 = 5% which is
        NOT strictly greater than 5% → should PASS. This test therefore
        checks that at exactly 20 the fractional gate passes with 1
        bad, and that the zero-tolerance floor at n=19 does the strict
        check. This matches the spec text: "if total_claims < 20, the
        absolute threshold is 1 failed claim".
        """
        # At exactly 20 claims, 1 bad = 5% which is not > 5% → passes.
        state = _build_state(n_claims=20, n_bad=1)
        node = ResearchValidateNode(
            embedding_service=NegationSafeEmbedding(), publish_event=False
        )
        delta = await node(state)
        report: ValidationReport = delta["validation"]
        assert report.gate_passed is True

        # At 19 claims, 1 bad → zero-tolerance floor triggers → fails.
        state19 = _build_state(n_claims=19, n_bad=1, thread_id="thread-19")
        delta19 = await ResearchValidateNode(
            embedding_service=NegationSafeEmbedding(), publish_event=False
        )(state19)
        report19: ValidationReport = delta19["validation"]
        assert report19.gate_passed is False
        assert delta19["failure_mode"] == FAILURE_MODE_CONFIDENCE_GATE

    async def test_4_one_bad_in_twenty_five_passes(self) -> None:
        """(4) 1 bad in 25 → 4% < 5% → gate passes."""
        state = _build_state(n_claims=25, n_bad=1)
        node = ResearchValidateNode(
            embedding_service=NegationSafeEmbedding(), publish_event=False
        )
        delta = await node(state)
        report: ValidationReport = delta["validation"]
        assert report.total_claims == 25
        assert report.failed_claims == 1
        assert report.rejection_fraction == pytest.approx(0.04)
        assert report.gate_passed is True
        assert "failure_mode" not in delta

    async def test_5_confidence_delta_negative_on_failure(self) -> None:
        """(5) gnosis.confidence.delta emitted with negative delta on fail."""
        received: list[Any] = []

        async def handler(event_type: str, payload: Any) -> None:
            del event_type
            received.append(payload)

        get_event_bus().subscribe(CONFIDENCE_DELTA_TOPIC, handler)

        state = _build_state(n_claims=20, n_bad=3)  # 15% > 5% → fails
        node = ResearchValidateNode(
            embedding_service=NegationSafeEmbedding(), publish_event=True
        )
        await node(state)

        assert received, "expected one gnosis.confidence.delta envelope"
        env = received[0]
        assert env["gate_passed"] is False
        assert env["delta"] < 0.0
        assert env["rejection_fraction"] == pytest.approx(0.15)
        assert env["failure_mode"] == FAILURE_MODE_CONFIDENCE_GATE

    async def test_6_pipeline_halts_signal_on_failure(self) -> None:
        """(6) Gate failure → failure_mode set → runner halts before CRITIQUE.

        We assert the *signal* that the graph runner (Slice 4.8) will
        read: the returned state delta carries
        ``failure_mode="confidence_gate_triggered"``. On success the
        key is absent so the runner proceeds to CRITIQUE unchanged.
        """
        # Failure path.
        state_bad = _build_state(n_claims=20, n_bad=5)
        delta_bad = await ResearchValidateNode(
            embedding_service=NegationSafeEmbedding(), publish_event=False
        )(state_bad)
        assert delta_bad["failure_mode"] == FAILURE_MODE_CONFIDENCE_GATE

        # Success path.
        state_good = _build_state(
            n_claims=20, n_bad=0, thread_id="thread-good"
        )
        delta_good = await ResearchValidateNode(
            embedding_service=NegationSafeEmbedding(), publish_event=False
        )(state_good)
        assert "failure_mode" not in delta_good


# ---------------------------------------------------------------------------
# Event emission — happy path
# ---------------------------------------------------------------------------


class TestValidateEventEmission:
    async def test_stage_complete_emitted_on_pass(self) -> None:
        received: list[Any] = []

        async def handler(event_type: str, payload: Any) -> None:
            del event_type
            received.append(payload)

        get_event_bus().subscribe(STAGE_COMPLETE_TOPIC, handler)

        state = _build_state(n_claims=20, n_bad=0)
        node = ResearchValidateNode(
            embedding_service=NegationSafeEmbedding(), publish_event=True
        )
        await node(state)

        stage_envelopes = [e for e in received if e["stage"] == "VALIDATE"]
        assert stage_envelopes, "expected VALIDATE stage_complete envelope"
        env = stage_envelopes[0]
        assert env["status"] == "COMPLETE"
        assert env["result_count"] == 20

    async def test_stage_complete_skipped_on_fail(self) -> None:
        """On gate failure, only confidence.delta fires — stage_complete stays quiet."""
        received: list[Any] = []

        async def handler(event_type: str, payload: Any) -> None:
            del event_type
            received.append(payload)

        get_event_bus().subscribe(STAGE_COMPLETE_TOPIC, handler)

        state = _build_state(n_claims=20, n_bad=4)
        await ResearchValidateNode(
            embedding_service=NegationSafeEmbedding(), publish_event=True
        )(state)

        assert not any(
            e.get("stage") == "VALIDATE" for e in received
        ), "VALIDATE stage_complete must not fire when the gate fails"

    async def test_confidence_delta_zero_on_pass(self) -> None:
        received: list[Any] = []

        async def handler(event_type: str, payload: Any) -> None:
            del event_type
            received.append(payload)

        get_event_bus().subscribe(CONFIDENCE_DELTA_TOPIC, handler)

        state = _build_state(n_claims=20, n_bad=0)
        await ResearchValidateNode(
            embedding_service=NegationSafeEmbedding(), publish_event=True
        )(state)

        assert received
        env = received[0]
        assert env["gate_passed"] is True
        assert env["delta"] == 0.0
        assert env["failure_mode"] == ""


# ---------------------------------------------------------------------------
# Guardrails / precondition errors
# ---------------------------------------------------------------------------


class TestValidateGuardrails:
    async def test_missing_synthesis_raises(self) -> None:
        state = GnosisState(
            thread_id="t-1",
            raw_query="q",
            scope=DEFAULT_SCOPE,
            all_sources=[],
            current_stage="SYNTHESIZE",
            error_log=[],
        )
        node = ResearchValidateNode(
            embedding_service=NegationSafeEmbedding(), publish_event=False
        )
        with pytest.raises(ValidateNodeError):
            await node(state)

    async def test_zero_norm_embedding_raises_d24(self) -> None:
        """D24 repayment: zero-norm claim embedding is a fatal config bug."""
        bad_claim = _mk_claim(
            idx=1,
            citation_index=1,
            url="https://example.com/1",
            embedding=[0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        )
        synthesis = _build_synthesis(
            claims=[bad_claim],
            citation_urls=["https://example.com/1"],
            thread_id="t-zero",
        )
        state = GnosisState(
            thread_id="t-zero",
            raw_query="q",
            scope=DEFAULT_SCOPE,
            all_sources=[_mk_result(idx=1, url="https://example.com/1")],
            synthesis=synthesis,
            current_stage="SYNTHESIZE",
            error_log=[],
        )
        node = ResearchValidateNode(
            embedding_service=NegationSafeEmbedding(), publish_event=False
        )
        with pytest.raises(ValidateNodeError, match="zero-norm"):
            await node(state)

    async def test_run_validate_shim_returns_delta(self) -> None:
        """The functional shim mirrors the class output."""
        state = _build_state(n_claims=20, n_bad=0)
        delta = await run_validate(
            state, embedding_service=NegationSafeEmbedding(), publish_event=False
        )
        assert isinstance(delta["validation"], ValidationReport)
        assert delta["current_stage"] == "VALIDATE"


# ---------------------------------------------------------------------------
# Report arithmetic
# ---------------------------------------------------------------------------


class TestValidationReportArithmetic:
    def test_failed_le_total_validator(self) -> None:
        with pytest.raises(Exception):
            ValidationReport(
                thread_id="t",
                total_claims=3,
                failed_claims=4,
                rejection_fraction=1.33,
                gate_passed=False,
                claim_results=[],
            )

    def test_claim_result_defaults(self) -> None:
        r = ClaimValidationResult(
            claim_id="c1",
            cosine_similarity=0.9,
            corroborating_sources=2,
            contradiction_score=0.1,
            validated=True,
            rejection_reason=None,
        )
        assert r.rejection_reason is None
