"""DELIVER stage — pipeline terminus (Slice 4.10 network write-backs).

Slice 4.9 shipped the pure-Python report assembly + in-process
persistence + event book-end schemas. Slice 4.10 now adds the two
network write-back paths from phase-04-gnosis-plugin.md §4.H (lines
403–440):

1. **Knowsys MCP write-back** — ``POST http://localhost:8011/notes``
   with the report body rendered with ``[Source](url)`` inline
   citations. Non-fatal: on network failure or 5xx, log
   ``knowsys_writeback_failed=True`` and continue with
   ``knowsys_note_id=None`` per spec §4.H "risk" note.
2. **Qdrant claim-embedding upsert** into the ``rigpa_gnosis``
   collection. Uses the pre-computed ``claim_embedding`` from
   SYNTHESIZE — no re-embed. Failure is captured, ``embedding.ready``
   is suppressed, and the exception is re-raised to the caller
   (Qdrant upserts are fatal per the spec — unlike Knowsys, they are
   an on-cluster dependency that must succeed).
3. **``gnosis.embedding.ready`` emit inside a ``finally`` block** so
   the event fires only after a confirmed upsert (spec §4.H "risk"
   note: "emit only after Qdrant upsert is confirmed, not before").

Full responsibility list for the DELIVER stage as of Slice 4.10:

1. Guard: all four upstream state keys must be present.
2. Assemble the :class:`ResearchReport` via the pure-Python
   :func:`rigpa_gnosis.pipeline.prompts.report_writer.build_report`.
3. Knowsys MCP write-back → populate ``report.knowsys_note_id`` (or
   leave ``None`` on non-fatal failure).
4. Persist the report to ``research_stages`` (stage=``DELIVER``,
   status=``COMPLETE``) mirroring the Slice 4.4 SCOPE persistence
   pattern; bump ``research_threads.updated_at``.
5. Qdrant claim-embedding upsert; emit ``gnosis.embedding.ready``
   inside a ``finally`` block only when the upsert succeeded.
6. Emit ``gnosis.research.started`` (§4.H line 405 makes DELIVER the
   authoritative emitter so ``started`` and the final ``stage_complete``
   book-end the thread in one write path).
7. Emit ``gnosis.research.stage_complete`` with ``stage="DELIVER"``,
   ``scope_hash=state["scope"].scope_hash``, and
   ``result_count=len(report.claims)``.

Debts D29 (Knowsys write-back) and D30 (Qdrant upsert + emit) are
repaid by this slice.

Contract kept stable across the Slice 4.8 → 4.9 transition:

* Still keyed on ``state["synthesis"]`` presence (raises
  :class:`DeliverNodeError` otherwise).
* Still sets ``current_stage="DELIVER"`` on the outgoing delta.
* Adds a new ``final`` key carrying the :class:`ResearchReport` so
  the HTTP layer / graph-runner tests can read it without re-fetching
  from the database.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from rigpa_gnosis.models.research import ResearchStage, ResearchThread
from rigpa_gnosis.pipeline.prompts.report_writer import build_report
from rigpa_gnosis.pipeline.schemas import ResearchReport
from rigpa_gnosis.pipeline.state import GnosisState
from rigpa_gnosis.services.events import (
    publish_embedding_ready,
    publish_research_started,
    publish_stage_complete,
)
from rigpa_gnosis.services.knowsys_writeback import KnowsysWritebackClient
from rigpa_gnosis.services.qdrant_upserter import QdrantClaimUpserter

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["run_deliver", "ResearchDeliverNode", "DeliverNodeError"]

log = logging.getLogger(__name__)


class DeliverNodeError(RuntimeError):
    """Raised when DELIVER cannot assemble or persist the report.

    Raised when a prerequisite state key is missing (``synthesis`` /
    ``validation`` / ``critique`` / ``scope`` / ``thread_id``) — those
    all mean the graph is malformed or an upstream node returned
    without setting its output key. Not raised for Knowsys transport
    failures (those are non-fatal per §4.H "risk" note) but IS raised
    for Qdrant upsert failures, which the caller re-raises after the
    ``finally`` block has suppressed the ``embedding.ready`` emit.
    """


class ResearchDeliverNode:
    """OO wrapper mirroring :class:`ResearchScopeNode` / ``…SynthesizeNode``.

    The functional :func:`run_deliver` shim below is the LangGraph
    entry point; this class exists so callers who need dependency
    injection (an :class:`AsyncSession`, custom publish toggles) can
    instantiate directly.
    """

    def __init__(
        self,
        *,
        session: "AsyncSession | None" = None,
        publish_event: bool = True,
        knowsys_client: KnowsysWritebackClient | None = None,
        qdrant_upserter: QdrantClaimUpserter | None = None,
    ) -> None:
        self._session = session
        self._publish_event = publish_event
        self._knowsys_client = knowsys_client
        self._qdrant_upserter = qdrant_upserter

    async def __call__(self, state: GnosisState) -> dict[str, Any]:
        """Execute the DELIVER stage and return a LangGraph state delta.

        Returns a partial ``GnosisState`` with keys ``final`` (the
        :class:`ResearchReport`) and ``current_stage="DELIVER"``.
        """
        thread_id = state.get("thread_id")
        raw_query = state.get("raw_query", "")
        scope = state.get("scope")
        synthesis = state.get("synthesis")
        validation = state.get("validation")
        critique = state.get("critique")

        if not thread_id:
            raise DeliverNodeError(
                "state['thread_id'] is required for DELIVER stage"
            )
        if scope is None:
            raise DeliverNodeError(
                "DELIVER entered without state['scope'] — SCOPE did not run."
            )
        if synthesis is None:
            raise DeliverNodeError(
                "DELIVER entered without state['synthesis'] — "
                "SYNTHESIZE did not run."
            )
        if validation is None:
            raise DeliverNodeError(
                "DELIVER entered without state['validation'] — "
                "VALIDATE did not run."
            )
        if critique is None:
            raise DeliverNodeError(
                "DELIVER entered without state['critique'] — "
                "CRITIQUE did not run."
            )

        report = build_report(
            scope=scope,
            synthesis=synthesis,
            validation=validation,
            critique=critique,
        )

        # --- Slice 4.10: Knowsys MCP write-back (non-fatal) -----------
        if self._knowsys_client is not None:
            note_id = await self._knowsys_client.post_note(report=report)
            if note_id is not None:
                # ResearchReport is not frozen — mutate in place so the
                # persistence path and the returned delta both see the
                # populated note_id. model_copy would work too but
                # would force re-construction of the whole report.
                report.knowsys_note_id = note_id
        else:
            log.debug(
                "gnosis.deliver.no_knowsys_client",
                extra={"thread_id": thread_id},
            )

        if self._session is not None:
            await self._persist_stage(
                session=self._session,
                thread_id=thread_id,
                report=report,
                scope_hash=scope.scope_hash,
            )
        else:
            log.debug(
                "gnosis.deliver.no_session",
                extra={"thread_id": thread_id},
            )

        # --- Slice 4.10: Qdrant upsert + embedding.ready in finally ---
        # Per spec §4.H "risk" note: emit gnosis.embedding.ready ONLY
        # after the Qdrant upsert is confirmed. The ``finally`` block
        # captures the confirmed count and emits (or suppresses) the
        # event; Qdrant exceptions propagate to the caller.
        upsert_ok = False
        upsert_count = 0
        upsert_error: BaseException | None = None
        try:
            if self._qdrant_upserter is not None:
                upsert_count = await self._qdrant_upserter.upsert_claims(
                    report=report,
                )
                upsert_ok = True
            else:
                log.debug(
                    "gnosis.deliver.no_qdrant_upserter",
                    extra={"thread_id": thread_id},
                )
        except Exception as exc:  # noqa: BLE001 — propagate after finally
            upsert_error = exc
            log.error(
                "gnosis.deliver.qdrant_upsert_failed",
                extra={
                    "thread_id": thread_id,
                    "error_class": type(exc).__name__,
                },
                exc_info=True,
            )
        finally:
            if upsert_ok and self._publish_event and self._qdrant_upserter is not None:
                try:
                    await publish_embedding_ready(
                        thread_id=thread_id,
                        claim_count=upsert_count,
                        collection_name=self._qdrant_upserter.collection_name,
                        model_id=self._first_embedding_model_id(report) or "",
                    )
                except Exception:  # noqa: BLE001 — event bus is best-effort
                    log.warning(
                        "gnosis.deliver.embedding_ready_publish_failed",
                        extra={"thread_id": thread_id},
                        exc_info=True,
                    )

        if upsert_error is not None:
            # Re-raise AFTER the finally block has run — keeps the
            # spec §4.H invariant that embedding.ready must not fire
            # on failure, while still surfacing the fault upward.
            raise upsert_error

        if self._publish_event:
            # ``gnosis.research.started`` — spec §4.H line 405 book-end.
            try:
                await publish_research_started(
                    thread_id=thread_id,
                    raw_query=raw_query,
                    user_id="",
                )
            except Exception:  # noqa: BLE001 — event bus is best-effort
                log.warning(
                    "gnosis.deliver.research_started_publish_failed",
                    extra={"thread_id": thread_id},
                    exc_info=True,
                )

            # ``gnosis.research.stage_complete`` — closes the thread.
            try:
                await publish_stage_complete(
                    thread_id=thread_id,
                    scope_hash=scope.scope_hash,
                    stage="DELIVER",
                    status="COMPLETE",
                    result_count=len(report.claims),
                )
            except Exception:  # noqa: BLE001
                log.warning(
                    "gnosis.deliver.stage_complete_publish_failed",
                    extra={"thread_id": thread_id},
                    exc_info=True,
                )

        log.info(
            "gnosis.deliver.complete",
            extra={
                "thread_id": thread_id,
                "scope_hash": scope.scope_hash,
                "section_count": len(report.sections),
                "qdrant_upsert_count": upsert_count,
                "claim_count": len(report.claims),
                "knowsys_note_id": report.knowsys_note_id,  # None in 4.9
            },
        )

        return {
            "final": report,
            "current_stage": "DELIVER",
        }

    async def _persist_stage(
        self,
        *,
        session: "AsyncSession",
        thread_id: str,
        report: ResearchReport,
        scope_hash: str,
    ) -> None:
        """Upsert the DELIVER row in ``research_stages``.

        Mirrors :py:meth:`ResearchScopeNode._persist_stage` (Slice 4.4)
        so the same dialect-agnostic ``SELECT``-then-``INSERT/UPDATE``
        pattern runs on Postgres and SQLite. ADR-007 within-plugin FK
        carve-out applies: both tables are Gnosis-owned.

        Also bumps ``research_threads.updated_at`` — the ORM has no
        ``status`` column (Slice 4.3 chose per-stage status in
        ``research_stages`` over a thread-level column), so ``updated_at``
        is the closest observable "thread advanced" signal for
        consumers polling the threads table.
        """
        from sqlalchemy import select

        now = datetime.now(timezone.utc)

        # Ensure the thread row exists (idempotent — DELIVER is normally
        # invoked after SCOPE already inserted the row, but tests may
        # skip earlier stages).
        thread_row = await session.get(ResearchThread, thread_id)
        if thread_row is None:
            session.add(
                ResearchThread(
                    thread_id=thread_id,
                    raw_query=report.scope.refined_query,
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            thread_row.updated_at = now

        # Serialise the report to JSON via pydantic v2's model_dump_json
        # (handles datetime + nested ProvenanceRecord correctly).
        payload_json = report.model_dump_json()

        # Sanity: model_dump_json must be a valid JSON string.
        # (Cheap guard against future schema drift; costs a parse.)
        try:
            json.loads(payload_json)
        except json.JSONDecodeError as exc:  # pragma: no cover
            raise DeliverNodeError(
                f"ResearchReport serialisation produced invalid JSON: {exc}"
            ) from exc

        stmt = select(ResearchStage).where(
            ResearchStage.thread_id == thread_id,
            ResearchStage.stage == "DELIVER",
        )
        existing = (await session.execute(stmt)).scalar_one_or_none()
        if existing is None:
            session.add(
                ResearchStage(
                    thread_id=thread_id,
                    stage="DELIVER",
                    status="COMPLETE",
                    scope_hash=scope_hash,
                    payload_json=payload_json,
                    completed_at=now,
                )
            )
        else:
            existing.status = "COMPLETE"
            existing.scope_hash = scope_hash
            existing.payload_json = payload_json
            existing.completed_at = now

        await session.flush()

    @staticmethod
    def _first_embedding_model_id(report: ResearchReport) -> str | None:
        """Return the ``embedding_model_id`` of the first claim, or None.

        Slice 4.10 assumes all claims share an embedding model within a
        single research thread (SYNTHESIZE uses one
        :class:`LocalEmbeddingService` instance per invocation), so
        the first claim's model id is representative. Used to populate
        :attr:`EmbeddingReadyPayload.model_id`.
        """
        for claim in report.claims:
            prov = claim.provenance
            model_id = getattr(prov, "embedding_model_id", None)
            if model_id:
                return str(model_id)
        return None


async def run_deliver(
    state: GnosisState,
    *,
    session: "AsyncSession | None" = None,
    publish_event: bool = True,
    knowsys_client: KnowsysWritebackClient | None = None,
    qdrant_upserter: QdrantClaimUpserter | None = None,
) -> dict[str, Any]:
    """Functional shim over :class:`ResearchDeliverNode` for LangGraph.

    Mirrors :func:`~rigpa_gnosis.pipeline.nodes.scope.run_scope` so a
    graph builder can write ``g.add_node("stage_deliver", run_deliver)``
    (Slice 4.8's ``STAGE_NODE_NAMES`` mapping already uses the
    ``stage_`` prefix to avoid state-key collisions per LangGraph 0.2).

    Args:
        state: The running :class:`GnosisState`.
        session: Optional :class:`AsyncSession` for persistence. When
            omitted, the node still assembles the report and emits
            events but does not write to ``research_stages`` (Slice
            4.9 mirrors the Slice 4.3 SCOPE degradation path so
            in-memory graph tests can run without a database).
        publish_event: When False, skip the three event emits
            (``research.started`` / ``stage_complete`` /
            ``embedding.ready``). Used by unit tests that assert on the
            returned delta only.
        knowsys_client: Optional :class:`KnowsysWritebackClient` for
            the Slice 4.10 write-back. When omitted, DELIVER skips the
            call and leaves ``report.knowsys_note_id=None``.
        qdrant_upserter: Optional :class:`QdrantClaimUpserter` for the
            Slice 4.10 claim-embedding upsert. When omitted, DELIVER
            skips the upsert and suppresses the ``embedding.ready``
            emit (the event fires only after a confirmed upsert per
            spec §4.H "risk" note).

    Returns:
        Partial ``GnosisState`` delta with keys ``final`` and
        ``current_stage``.
    """
    node = ResearchDeliverNode(
        session=session,
        publish_event=publish_event,
        knowsys_client=knowsys_client,
        qdrant_upserter=qdrant_upserter,
    )
    return await node(state)
