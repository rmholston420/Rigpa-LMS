"""Tests for the DELIVER stage (Slice 4.9).

Verifies the two Slice-4.9 acceptance criteria from
``phase-04-gnosis-plugin.md`` \u00a74.H:

1. Given a complete :class:`GnosisState`, the DELIVER stage returns a
   :class:`ResearchReport` with non-empty ``sections``.
2. Every claim in the returned report has ``provenance.source_url``
   non-None.

Plus Slice-4.9 book-end wiring:

* ``gnosis.research.started`` is emitted from DELIVER (spec \u00a74.H line
  405 makes DELIVER the authoritative emitter so ``started`` and the
  final ``stage_complete`` book-end the thread in one write path).
* ``gnosis.research.stage_complete`` is emitted with ``stage="DELIVER"``
  and the frozen ``scope_hash``.
* ``knowsys_note_id`` is ``None`` in Slice 4.9 (Knowsys MCP write-back
  lands with Slice 4.10 per debt D29).
* Rejected claims are dropped from sections but retained in
  ``report.claims`` for the audit trail.
* Report is persisted to ``research_stages`` with ``stage="DELIVER"``
  when an :class:`AsyncSession` is supplied (mirrors the Slice 4.4
  SCOPE persistence pattern).

Assertions #3, #4, #5 from spec \u00a74.H are **deferred to Slice 4.10**
(Knowsys MCP write-back + Qdrant upsert + ``gnosis.embedding.ready``
emit) and appear here as ``pytest.mark.skip`` markers so the intent
survives across the two-slice boundary.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import pytest

from rigpa.core.events import get_event_bus
from rigpa.protocols.provenance import ProvenanceRecord

from rigpa_gnosis.models.research import ResearchStage, ResearchThread
from rigpa_gnosis.pipeline.nodes.deliver import (
    DeliverNodeError,
    ResearchDeliverNode,
    run_deliver,
)
from rigpa_gnosis.pipeline.schemas import (
    Claim,
    ClaimValidationResult,
    CritiqueNote,
    CritiqueReport,
    ReportSection,
    ResearchReport,
    ResearchScope,
    SynthesisOutput,
    ValidationReport,
)
from rigpa_gnosis.pipeline.state import GnosisState
from rigpa_gnosis.services.events import (
    RESEARCH_STARTED_TOPIC,
    STAGE_COMPLETE_TOPIC,
)


# ---------------------------------------------------------------------------
# Fixtures / factories
# ---------------------------------------------------------------------------


def _mk_scope() -> ResearchScope:
    return ResearchScope(
        refined_query="What is the boundary condition of nirvikalpa samadhi?",
        sub_questions=[
            "How does classical yoga define nirvikalpa samadhi?",
            "How does Dzogchen distinguish rigpa from nirvikalpa?",
        ],
        domain_tags=["dzogchen", "yoga"],
    )


def _mk_provenance(url: str = "https://example.org/dzogchen") -> ProvenanceRecord:
    return ProvenanceRecord(
        source_url=url,
        retrieval_timestamp=datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc),
        embedding_model_id="BAAI/bge-base-en-v1.5",
        confidence=0.9,
        trust_tier=3,
        license=None,
        commit_sha=None,
    )


def _mk_claim(idx: int, text: str, url: str) -> Claim:
    return Claim(
        claim_id=f"claim-{idx:02d}",
        text=text,
        provenance=_mk_provenance(url),
        claim_embedding=[0.1, 0.2, 0.3, 0.4],
        citation_index=idx,
    )


def _mk_synthesis(thread_id: str, claims: list[Claim]) -> SynthesisOutput:
    citation_list = [str(c.provenance.source_url) for c in claims]
    return SynthesisOutput(
        thread_id=thread_id,
        synthesis_prose="A short synthesis paragraph across yoga and Dzogchen.",
        claims=claims,
        citation_list=citation_list,
        synthesis_hash="a" * 64,
    )


def _mk_validation(
    thread_id: str,
    claims: list[Claim],
    *,
    rejected_ids: set[str] | None = None,
) -> ValidationReport:
    rejected_ids = rejected_ids or set()
    results = [
        ClaimValidationResult(
            claim_id=c.claim_id,
            cosine_similarity=0.9,
            corroborating_sources=2,
            contradiction_score=0.1,
            validated=(c.claim_id not in rejected_ids),
            rejection_reason=(
                "cosine_below_threshold" if c.claim_id in rejected_ids else None
            ),
        )
        for c in claims
    ]
    total = len(claims)
    failed = len(rejected_ids)
    return ValidationReport(
        thread_id=thread_id,
        total_claims=total,
        failed_claims=failed,
        rejection_fraction=(failed / total) if total else 0.0,
        gate_passed=(failed / total) <= 0.05 if total else True,
        claim_results=results,
    )


def _mk_critique(thread_id: str, claims: list[Claim]) -> CritiqueReport:
    notes = [
        CritiqueNote(
            claim_id=c.claim_id,
            challenge_strength=0.1,
            counter_argument="",
            recommendation="accept",
        )
        for c in claims
    ]
    return CritiqueReport(
        thread_id=thread_id,
        critique_notes=notes,
        humility_caveat=None,
        post_critique_gate_passed=True,
    )


def _mk_state(
    *,
    thread_id: str = "thread-deliver-0001",
    reject_first: bool = False,
) -> GnosisState:
    scope = _mk_scope()
    claims = [
        _mk_claim(
            1,
            "Nirvikalpa samadhi in classical yoga is a nondual absorption "
            "beyond conceptual overlays.",
            "https://source-a.example.org/yoga",
        ),
        _mk_claim(
            2,
            "Dzogchen rigpa is the reflexive knowing of the ground, not "
            "a temporary absorption of yoga.",
            "https://source-b.example.org/dzogchen",
        ),
        _mk_claim(
            3,
            "Both traditions distinguish knowing from thinking, but map "
            "the distinction very differently.",
            "https://source-c.example.org/comparative",
        ),
    ]
    synthesis = _mk_synthesis(thread_id, claims)
    rejected = {claims[0].claim_id} if reject_first else set()
    validation = _mk_validation(thread_id, claims, rejected_ids=rejected)
    critique = _mk_critique(thread_id, claims)

    return GnosisState(
        thread_id=thread_id,
        raw_query="samadhi vs rigpa",
        scope=scope,
        synthesis=synthesis,
        validation=validation,
        critique=critique,
    )


# ---------------------------------------------------------------------------
# Event-bus capture helper (works for the in-process kernel EventBus)
# ---------------------------------------------------------------------------


class _EventCollector:
    """Records ``(topic, payload)`` tuples in publish order.

    Registered under DELIVER's two emit topics via
    :meth:`EventBus.subscribe`; the kernel bus (see
    ``rigpa.core.events.bus``) hands the handler ``(event_type, payload)``
    on every publish, which we append to :attr:`records`.
    """

    def __init__(self) -> None:
        self.records: list[tuple[str, dict]] = []


# ---------------------------------------------------------------------------
# Assertion 1 \u2014 report has non-empty sections
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_deliver_returns_report_with_non_empty_sections() -> None:
    state = _mk_state()
    delta = await run_deliver(state, publish_event=False)

    assert delta["current_stage"] == "DELIVER"
    report = delta["final"]
    assert isinstance(report, ResearchReport)
    assert len(report.sections) > 0, (
        "spec \u00a74.H acceptance #1 \u2014 report must carry at least one section"
    )
    # Every section must have at least one claim (report_writer drops
    # empty buckets before returning).
    for section in report.sections:
        assert isinstance(section, ReportSection)
        assert len(section.claims) >= 1


# ---------------------------------------------------------------------------
# Assertion 2 \u2014 every claim has provenance.source_url non-None
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_all_claims_have_provenance_source_url() -> None:
    state = _mk_state()
    delta = await run_deliver(state, publish_event=False)
    report: ResearchReport = delta["final"]

    for claim in report.claims:
        assert claim.provenance is not None
        assert claim.provenance.source_url is not None, (
            f"spec \u00a74.H acceptance #2 \u2014 claim {claim.claim_id} missing "
            f"provenance.source_url"
        )


# ---------------------------------------------------------------------------
# Book-end wiring \u2014 Slice 4.9
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_deliver_emits_research_started_and_stage_complete() -> None:
    collector = _EventCollector()
    bus = get_event_bus()

    # The kernel EventBus (rigpa.core.events.bus) exposes
    # ``subscribe(event_type, handler)`` where ``handler`` receives the
    # (event_type, payload) pair. Wrap the collector so both topics
    # funnel into the same records list.
    async def _handler(event_type: str, payload: dict) -> None:
        collector.records.append((event_type, payload))

    bus.subscribe(RESEARCH_STARTED_TOPIC, _handler)
    bus.subscribe(STAGE_COMPLETE_TOPIC, _handler)

    state = _mk_state(thread_id="thread-events-0001")
    try:
        await run_deliver(state, publish_event=True)
    finally:
        # Clean up so subsequent tests don't accumulate handlers.
        bus.unsubscribe(RESEARCH_STARTED_TOPIC, _handler)
        bus.unsubscribe(STAGE_COMPLETE_TOPIC, _handler)

    topics = [t for t, _ in collector.records]
    assert RESEARCH_STARTED_TOPIC in topics, (
        "DELIVER must emit gnosis.research.started (spec \u00a74.H line 405)"
    )
    assert STAGE_COMPLETE_TOPIC in topics, (
        "DELIVER must emit gnosis.research.stage_complete"
    )

    # Find the stage_complete envelope and verify it carries stage=DELIVER
    # + the frozen scope_hash from state.
    for topic, payload in collector.records:
        if topic == STAGE_COMPLETE_TOPIC:
            assert payload.get("stage") == "DELIVER"
            assert payload.get("scope_hash") == state["scope"].scope_hash
            assert payload.get("status") == "COMPLETE"
            break
    else:
        pytest.fail("stage_complete payload not captured")


# ---------------------------------------------------------------------------
# Rejected-claim behaviour
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_rejected_claims_dropped_from_sections_but_retained_in_report() -> None:
    state = _mk_state(reject_first=True)
    delta = await run_deliver(state, publish_event=False)
    report: ResearchReport = delta["final"]

    # All original claims survive in report.claims (audit trail).
    assert len(report.claims) == 3

    # Rejected claim id should NOT appear inside any section's claims.
    all_section_claim_ids = {
        c.claim_id for section in report.sections for c in section.claims
    }
    assert "claim-01" not in all_section_claim_ids


# ---------------------------------------------------------------------------
# knowsys_note_id is None in Slice 4.9 (Knowsys writeback \u2192 Slice 4.10)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_knowsys_note_id_is_none_in_slice_4_9() -> None:
    state = _mk_state()
    delta = await run_deliver(state, publish_event=False)
    report: ResearchReport = delta["final"]
    assert report.knowsys_note_id is None, (
        "Slice 4.9 keeps knowsys_note_id=None; Knowsys MCP writeback lands "
        "with Slice 4.10 (debt D29)"
    )


# ---------------------------------------------------------------------------
# Persistence — DELIVER row is written to research_stages
# ---------------------------------------------------------------------------
#
# Mirrors ``tests/stages/test_scope.py::_RecordingSession`` (Slice 4.4)
# so this file does not need a live SQLAlchemy engine — the assertions
# only need to verify that the right ORM rows were added / queried. A
# real end-to-end integration test lives in the Phase-04 fixture-corpus
# suite (debt D27, Slice 4.M).


class _RecordingResult:
    def scalar_one_or_none(self) -> None:
        return None


class _RecordingSession:
    """Minimal AsyncSession stand-in for the Slice-4.9 DELIVER path."""

    def __init__(self) -> None:
        self.gets: list[tuple[Any, Any]] = []
        self.added: list[Any] = []
        self.executions: list[Any] = []
        self.flushes: int = 0

    async def get(self, model: Any, ident: Any) -> Any:
        self.gets.append((model, ident))
        return None

    async def execute(self, statement: Any) -> _RecordingResult:
        self.executions.append(statement)
        return _RecordingResult()

    def add(self, instance: Any) -> None:
        self.added.append(instance)

    async def flush(self) -> None:
        self.flushes += 1


@pytest.mark.asyncio
async def test_deliver_persists_row_to_research_stages() -> None:
    """Given a session, DELIVER upserts (thread_id, 'DELIVER') into
    ``research_stages`` and bumps ``research_threads.updated_at``.

    Mirrors the Slice 4.4 SCOPE persistence pattern (see
    ``ResearchScopeNode._persist_stage``). Repays debt D22 + D25 by
    landing the DELIVER-side of the persistence gate.
    """
    state = _mk_state(thread_id="thread-persist-0001")
    session = _RecordingSession()
    node = ResearchDeliverNode(session=session, publish_event=False)  # type: ignore[arg-type]
    delta = await node(state)
    assert delta["current_stage"] == "DELIVER"

    # Thread lookup happened.
    assert len(session.gets) == 1
    assert session.gets[0][0] is ResearchThread
    assert session.gets[0][1] == "thread-persist-0001"

    # Stage SELECT executed (existence check).
    assert len(session.executions) == 1

    # Two ORM inserts: one ResearchThread + one ResearchStage.
    assert len(session.added) == 2
    thread_row = next(r for r in session.added if isinstance(r, ResearchThread))
    stage_row = next(r for r in session.added if isinstance(r, ResearchStage))

    assert thread_row.thread_id == "thread-persist-0001"
    assert stage_row.thread_id == "thread-persist-0001"
    assert stage_row.stage == "DELIVER"
    assert stage_row.status == "COMPLETE"
    assert stage_row.scope_hash == state["scope"].scope_hash

    # payload_json is a valid JSON string that round-trips to the
    # expected report shape.
    parsed = json.loads(stage_row.payload_json)
    assert parsed["thread_id"] == "thread-persist-0001"
    assert len(parsed["sections"]) >= 1
    for claim in parsed["claims"]:
        assert claim["provenance"]["source_url"] is not None

    # Node called flush() to make the writes visible.
    assert session.flushes == 1


@pytest.mark.asyncio
async def test_deliver_no_session_skips_persistence() -> None:
    """Without a session, DELIVER still assembles + returns the report."""
    state = _mk_state()
    delta = await run_deliver(state, publish_event=False)
    report: ResearchReport = delta["final"]
    assert isinstance(report, ResearchReport)
    assert len(report.sections) >= 1


# ---------------------------------------------------------------------------
# Prerequisite guards
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_deliver_raises_when_validation_missing() -> None:
    state = _mk_state()
    del state["validation"]  # type: ignore[misc]
    with pytest.raises(DeliverNodeError):
        await run_deliver(state, publish_event=False)


@pytest.mark.asyncio
async def test_deliver_raises_when_critique_missing() -> None:
    state = _mk_state()
    del state["critique"]  # type: ignore[misc]
    with pytest.raises(DeliverNodeError):
        await run_deliver(state, publish_event=False)


# ---------------------------------------------------------------------------
# Deferred to Slice 4.10 \u2014 Knowsys MCP + Qdrant + embedding.ready
# ---------------------------------------------------------------------------


@pytest.mark.skip(
    reason=(
        "Slice 4.10 debt D29: Knowsys MCP writeback populates "
        "knowsys_note_id. Slice 4.9 keeps it None."
    )
)
@pytest.mark.asyncio
async def test_knowsys_writeback_populates_note_id_on_200() -> None:
    """Spec \u00a74.H assertion #3 \u2014 deferred to Slice 4.10."""


@pytest.mark.skip(
    reason=(
        "Slice 4.10 debt D29: Knowsys MCP writeback is non-fatal; on 503 "
        "the pipeline continues with knowsys_note_id=None."
    )
)
@pytest.mark.asyncio
async def test_knowsys_writeback_non_fatal_on_503() -> None:
    """Spec \u00a74.H assertion #4 \u2014 deferred to Slice 4.10."""


@pytest.mark.skip(
    reason=(
        "Slice 4.10 debt D30: Qdrant claim-embedding upsert + "
        "gnosis.embedding.ready emit inside finally block."
    )
)
@pytest.mark.asyncio
async def test_embedding_ready_emitted_after_qdrant_upsert() -> None:
    """Spec \u00a74.H assertion #5 \u2014 deferred to Slice 4.10."""
