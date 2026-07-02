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

Slice 4.10 additionally covers assertions #3, #4, and #5 from spec
\u00a74.H (Knowsys MCP write-back on 200 + 503, and ``embedding.ready``
emit after a confirmed Qdrant upsert). Extra Slice-4.10 coverage:
embedding.ready is suppressed on upsert failure, ``format_note_body``
carries ``[Source](url)`` inline citations, and ``claim_point_id`` is
stable across processes.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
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
    EMBEDDING_READY_TOPIC,
    RESEARCH_STARTED_TOPIC,
    STAGE_COMPLETE_TOPIC,
)
from rigpa_gnosis.services.knowsys_writeback import (
    format_note_body,
)
from rigpa_gnosis.services.qdrant_upserter import (
    QdrantClaimUpserter,
    claim_point_id,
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
        retrieval_timestamp=datetime(2026, 7, 1, 12, 0, tzinfo=UTC),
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
async def test_knowsys_note_id_is_none_without_client() -> None:
    """When no ``KnowsysWritebackClient`` is injected, DELIVER leaves
    ``knowsys_note_id`` unset.

    This is the Slice-4.9 default and remains the degraded path in
    Slice 4.10 for tests and in-memory graph runs that don't wire the
    network client.
    """
    state = _mk_state()
    delta = await run_deliver(state, publish_event=False)
    report: ResearchReport = delta["final"]
    assert report.knowsys_note_id is None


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


class _UniqueViolation(Exception):
    """Stand-in for asyncpg UniqueViolationError on research_threads_pkey."""


class _FlushableSession:
    """AsyncSession stand-in modelling ``autoflush=False`` + a PK constraint.

    Faithfully reproduces the two behaviours that caused the live
    duplicate-key failure so the regression is actually exercised without a
    real Postgres:

    * ``get`` returns only *flushed* (persistent) rows keyed by primary key;
      a pending (added-but-unflushed) ``ResearchThread`` is invisible, exactly
      as under ``autoflush=False``. So without an explicit flush after the
      insert, each stage's ``get`` misses the pending thread and adds another.
    * ``flush`` promotes pending rows to persistent and raises
      :class:`_UniqueViolation` if two *distinct* ``ResearchThread`` objects
      share a primary key (models ``research_threads_pkey``).
    """

    def __init__(self, *, existing_threads: tuple[ResearchThread, ...] = ()) -> None:
        self.threads: dict[str, ResearchThread] = {
            t.thread_id: t for t in existing_threads
        }
        self._pending: list[Any] = []
        self.flushes = 0

    async def get(self, model: Any, ident: Any) -> Any:
        if model is ResearchThread:
            return self.threads.get(ident)
        return None

    async def execute(self, statement: Any) -> _RecordingResult:
        return _RecordingResult()

    def add(self, instance: Any) -> None:
        self._pending.append(instance)

    async def flush(self) -> None:
        self.flushes += 1
        for obj in self._pending:
            if isinstance(obj, ResearchThread):
                existing = self.threads.get(obj.thread_id)
                if existing is not None and existing is not obj:
                    raise _UniqueViolation(
                        "duplicate key value violates unique constraint "
                        f'"research_threads_pkey": {obj.thread_id}'
                    )
                self.threads[obj.thread_id] = obj
        self._pending = [o for o in self._pending if not isinstance(o, ResearchThread)]


@pytest.mark.asyncio
async def test_get_or_create_thread_is_single_shot() -> None:
    """Repeated get-or-create for one thread_id inserts exactly one row.

    Regression guard for the live ``research_threads_pkey`` collision: the
    helper must return the same persistent instance on every call and never
    add a second ``ResearchThread`` for the same id.
    """
    from rigpa_gnosis.pipeline.nodes._persistence import get_or_create_thread

    session = _FlushableSession()
    now = datetime.now(UTC)

    first = await get_or_create_thread(
        session, thread_id="t-idem", raw_query="q", now=now  # type: ignore[arg-type]
    )
    second = await get_or_create_thread(
        session, thread_id="t-idem", raw_query="q", now=now  # type: ignore[arg-type]
    )
    third = await get_or_create_thread(
        session, thread_id="t-idem", raw_query="q", now=now  # type: ignore[arg-type]
    )

    assert first is second is third
    assert list(session.threads) == ["t-idem"]


@pytest.mark.asyncio
async def test_thread_persist_idempotent_across_stages() -> None:
    """SCOPE then DELIVER share one ``autoflush=False`` session → one thread.

    Reproduces the live failure: SCOPE persists the thread first, then DELIVER
    persists after CRITIQUE. Because the session never autoflushes, the fix
    must flush the thread on insert so DELIVER's ``get`` finds it instead of
    inserting a duplicate. Asserts DELIVER does NOT raise and exactly one
    ``research_threads`` row exists.
    """
    from rigpa_gnosis.pipeline.nodes.scope import ResearchScopeNode

    thread_id = "thread-idem-xstage-0001"
    session = _FlushableSession()

    scope_node = ResearchScopeNode(session=session, publish_event=False)  # type: ignore[arg-type]
    await scope_node._persist_stage(
        session=session,  # type: ignore[arg-type]
        thread_id=thread_id,
        scope=_mk_scope(),
    )
    assert list(session.threads) == [thread_id]

    state = _mk_state(thread_id=thread_id)
    deliver_node = ResearchDeliverNode(session=session, publish_event=False)  # type: ignore[arg-type]
    # Must NOT raise _UniqueViolation — DELIVER finds the existing thread.
    await deliver_node(state)

    assert list(session.threads) == [thread_id]


@pytest.mark.asyncio
async def test_deliver_persist_idempotent_when_thread_exists() -> None:
    """DELIVER against a session where the thread row already exists.

    Bumps ``updated_at`` on the existing row and adds no second thread.
    """
    thread_id = "thread-preexisting-0001"
    created = datetime(2026, 1, 1, tzinfo=UTC)
    existing = ResearchThread(
        thread_id=thread_id,
        raw_query="prior query",
        created_at=created,
        updated_at=created,
    )
    session = _FlushableSession(existing_threads=(existing,))

    state = _mk_state(thread_id=thread_id)
    node = ResearchDeliverNode(session=session, publish_event=False)  # type: ignore[arg-type]
    await node(state)
    await node(state)  # run twice — still idempotent

    assert list(session.threads) == [thread_id]
    assert session.threads[thread_id] is existing
    assert existing.updated_at > created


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

    # Node flushed twice: once inside get_or_create_thread (so the thread
    # row is persistent/visible to later stages under autoflush=False) and
    # once at the end of _persist_stage to make the stage write visible.
    assert session.flushes == 2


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
# Slice 4.10 — Knowsys MCP writeback + Qdrant upsert + embedding.ready
# ---------------------------------------------------------------------------
#
# The three tests below cover spec §4.H acceptance criteria #3, #4,
# and #5 respectively. Slice 4.9 reserved these as `pytest.mark.skip`
# markers; Slice 4.10 makes them live.
#
# Both fakes below (StubKnowsysClient / StubQdrantClient) implement
# the narrow slice of each real client that DELIVER touches. Full
# integration tests against a running Knowsys MCP server and a real
# Qdrant node live in the Phase-04 fixture-corpus suite (debt D27,
# Slice 4.M).


class _StubKnowsysClient:
    """Records calls to ``post_note`` and returns a configurable result.

    A drop-in for :class:`KnowsysWritebackClient` — the DELIVER node
    only calls ``post_note(*, report)`` on the injected instance, so
    duck-typing keeps this fake tiny.
    """

    def __init__(self, *, return_value: str | None) -> None:
        self._return_value = return_value
        self.calls: list[Any] = []

    async def post_note(self, *, report: ResearchReport) -> str | None:
        self.calls.append(report)
        return self._return_value


class _StubAsyncQdrantClient:
    """Minimal :class:`AsyncQdrantClient` stand-in.

    Records ``upsert`` and ``create_collection`` calls; ``get_collection``
    is configurable to simulate both a warm collection (returns dict)
    and a cold one (raises). No qdrant-client type imports required
    for the stub — the real ``QdrantClaimUpserter`` imports lazily
    inside its method.
    """

    def __init__(self, *, collection_exists: bool = True) -> None:
        self._collection_exists = collection_exists
        self.upserts: list[dict[str, Any]] = []
        self.creations: list[dict[str, Any]] = []

    async def get_collection(self, collection_name: str) -> Any:
        if self._collection_exists:
            return {"name": collection_name}
        raise RuntimeError(f"collection {collection_name!r} not found")

    async def create_collection(
        self, *, collection_name: str, vectors_config: Any
    ) -> None:
        self.creations.append(
            {"collection_name": collection_name, "vectors_config": vectors_config}
        )
        self._collection_exists = True

    async def upsert(
        self,
        *,
        collection_name: str,
        points: list[Any],
        wait: bool = True,
    ) -> None:
        self.upserts.append(
            {"collection_name": collection_name, "points": points, "wait": wait}
        )


# ---------------------------------------------------------------------------
# Assertion #3 — Knowsys writeback populates knowsys_note_id on 200
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_knowsys_writeback_populates_note_id_on_200() -> None:
    """Spec §4.H assertion #3 — Slice 4.10."""
    stub = _StubKnowsysClient(return_value="note-abcdef12")
    state = _mk_state(thread_id="thread-knowsys-200")
    delta = await run_deliver(
        state,
        publish_event=False,
        knowsys_client=stub,  # type: ignore[arg-type]
    )
    report: ResearchReport = delta["final"]
    assert report.knowsys_note_id == "note-abcdef12"
    assert len(stub.calls) == 1
    assert stub.calls[0] is report


# ---------------------------------------------------------------------------
# Assertion #4 — Knowsys writeback non-fatal on 503
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_knowsys_writeback_non_fatal_on_503() -> None:
    """Spec §4.H assertion #4 — Slice 4.10.

    ``KnowsysWritebackClient.post_note`` returns ``None`` on 5xx (its
    own internal logic — verified separately by
    ``test_format_note_body_and_client_semantics`` below). DELIVER
    must accept that and continue without raising.
    """
    stub = _StubKnowsysClient(return_value=None)
    state = _mk_state(thread_id="thread-knowsys-503")
    # Must not raise.
    delta = await run_deliver(
        state,
        publish_event=False,
        knowsys_client=stub,  # type: ignore[arg-type]
    )
    report: ResearchReport = delta["final"]
    assert report.knowsys_note_id is None
    assert delta["current_stage"] == "DELIVER"


# ---------------------------------------------------------------------------
# Assertion #5 — embedding.ready emitted with correct claim_count
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_embedding_ready_emitted_after_qdrant_upsert() -> None:
    """Spec §4.H assertion #5 — Slice 4.10."""
    collector = _EventCollector()
    bus = get_event_bus()

    async def _handler(event_type: str, payload: dict) -> None:
        collector.records.append((event_type, payload))

    bus.subscribe(EMBEDDING_READY_TOPIC, _handler)

    qdrant_stub = _StubAsyncQdrantClient(collection_exists=True)
    upserter = QdrantClaimUpserter(
        client=qdrant_stub,  # type: ignore[arg-type]
        collection_name="rigpa_gnosis",
    )

    state = _mk_state(thread_id="thread-embedding-ready-001")
    try:
        delta = await run_deliver(
            state,
            publish_event=True,
            qdrant_upserter=upserter,
        )
    finally:
        bus.unsubscribe(EMBEDDING_READY_TOPIC, _handler)

    assert delta["current_stage"] == "DELIVER"

    # One upsert call, one embedding.ready emit, and the emit carries
    # the same claim_count the upsert wrote.
    assert len(qdrant_stub.upserts) == 1
    upsert_call = qdrant_stub.upserts[0]
    assert upsert_call["collection_name"] == "rigpa_gnosis"
    assert upsert_call["wait"] is True
    upserted_count = len(upsert_call["points"])
    assert upserted_count == 3  # three claims from _mk_state

    embedding_records = [
        (t, p) for t, p in collector.records if t == EMBEDDING_READY_TOPIC
    ]
    assert len(embedding_records) == 1, (
        "spec §4.H assertion #5 — exactly one gnosis.embedding.ready emit"
    )
    _, payload = embedding_records[0]
    assert payload["thread_id"] == "thread-embedding-ready-001"
    assert payload["claim_count"] == upserted_count
    assert payload["collection_name"] == "rigpa_gnosis"


# ---------------------------------------------------------------------------
# Extra Slice-4.10 coverage — embedding.ready is suppressed on upsert failure
# ---------------------------------------------------------------------------


class _FailingQdrantClient(_StubAsyncQdrantClient):
    async def upsert(self, **_: Any) -> None:
        raise RuntimeError("qdrant explosion")


@pytest.mark.asyncio
async def test_embedding_ready_suppressed_on_upsert_failure() -> None:
    """Spec §4.H risk note — embedding.ready must NOT emit before the
    Qdrant upsert is confirmed. On a raised exception, the ``finally``
    block skips the emit and the exception propagates.
    """
    collector = _EventCollector()
    bus = get_event_bus()

    async def _handler(event_type: str, payload: dict) -> None:
        collector.records.append((event_type, payload))

    bus.subscribe(EMBEDDING_READY_TOPIC, _handler)

    qdrant_stub = _FailingQdrantClient(collection_exists=True)
    upserter = QdrantClaimUpserter(
        client=qdrant_stub,  # type: ignore[arg-type]
        collection_name="rigpa_gnosis",
    )

    state = _mk_state(thread_id="thread-embedding-fail-001")
    try:
        with pytest.raises(RuntimeError, match="qdrant explosion"):
            await run_deliver(
                state,
                publish_event=True,
                qdrant_upserter=upserter,
            )
    finally:
        bus.unsubscribe(EMBEDDING_READY_TOPIC, _handler)

    embedding_records = [
        (t, p) for t, p in collector.records if t == EMBEDDING_READY_TOPIC
    ]
    assert embedding_records == [], (
        "spec §4.H risk note — embedding.ready must not fire on upsert failure"
    )


# ---------------------------------------------------------------------------
# Extra Slice-4.10 coverage — format_note_body carries [Source](url) citations
# ---------------------------------------------------------------------------


def test_format_note_body_carries_source_citations() -> None:
    """Spec §4.H — ``POST /notes`` body must carry ``[Source](url)``
    inline citations. The renderer under
    :func:`rigpa_gnosis.services.knowsys_writeback.format_note_body`
    is the single place this is enforced.
    """
    from rigpa_gnosis.pipeline.prompts.report_writer import build_report

    state = _mk_state(thread_id="thread-format-body")
    report = build_report(
        scope=state["scope"],
        synthesis=state["synthesis"],
        validation=state["validation"],
        critique=state["critique"],
    )
    body = format_note_body(report)
    assert "# " in body  # title heading
    assert "## Executive Summary" in body
    # Every claim with a source_url appears with a [Source](url) suffix.
    for claim in report.claims:
        url = str(claim.provenance.source_url)
        assert f"[Source]({url})" in body


# ---------------------------------------------------------------------------
# Extra Slice-4.10 coverage — claim_point_id is stable across processes
# ---------------------------------------------------------------------------


def test_claim_point_id_is_stable() -> None:
    """UUIDv5 hash for the same ``claim_id`` string is reproducible."""
    a = claim_point_id("claim-42")
    b = claim_point_id("claim-42")
    c = claim_point_id("claim-43")
    assert a == b
    assert a != c
    # UUID string form.
    assert len(a) == 36
    assert a.count("-") == 4
