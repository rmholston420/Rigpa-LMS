"""Gnosis event constants and publisher shims (mirrors Knowsys pattern).

The kernel provides a shared in-process
:class:`~rigpa.core.events.EventBus` via
:func:`~rigpa.core.events.get_event_bus`. This module:

* Centralises Gnosis event topic names so tests import a constant.
* Provides a typed publish shim wrapping the untyped
  ``EventBus.publish(topic, payload)`` API.
* Keeps payload construction aligned with the ADR-042 schemas registered
  in ``rigpa.protocols.events.gnosis.v1``.

Slice 4.3 wires ``gnosis.research.stage_complete`` (used by every stage
of the Gnosis research pipeline, starting with SCOPE).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from rigpa.core.events import get_event_bus
from rigpa.protocols.events.gnosis.v1 import (
    ConfidenceDeltaPayload,
    EmbeddingReadyPayload,
    ResearchStartedPayload,
    StageCompletePayload,
)

__all__ = [
    "CONFIDENCE_DELTA_TOPIC",
    "EMBEDDING_READY_TOPIC",
    "RESEARCH_STARTED_TOPIC",
    "STAGE_COMPLETE_TOPIC",
    "ConfidenceDeltaPayload",
    "EmbeddingReadyPayload",
    "ResearchStartedPayload",
    "StageCompletePayload",
    "publish_confidence_delta",
    "publish_embedding_ready",
    "publish_research_started",
    "publish_stage_complete",
]


#: ``gnosis.research.stage_complete`` — Phase 4 Gnosis research pipeline.
#: Every stage of ``SCOPE → SEARCH → SYNTHESIZE → VALIDATE → CRITIQUE →
#: DELIVER`` publishes exactly one envelope with this topic on successful
#: completion (see ``phase-04-gnosis-plugin.md`` §4).
STAGE_COMPLETE_TOPIC: str = "gnosis.research.stage_complete"

#: ``gnosis.confidence.delta`` — VALIDATE-stage 5%-gate signal (Slice 4.6).
#: Emitted whenever the confidence gate flips (fails), and reserved for
#: post-CRITIQUE re-evaluation in later slices. Distinct topic from
#: ``stage_complete`` because S3-Governance / APEX Intention consumers
#: only care about confidence changes, not per-stage envelopes.
CONFIDENCE_DELTA_TOPIC: str = "gnosis.confidence.delta"

#: ``gnosis.research.started`` — Phase 4 pipeline thread-open envelope.
#: Slice 4.9 registers the schema (see
#: ``rigpa.protocols.events.gnosis.v1.research_started``) and emits
#: the envelope from the DELIVER stage — spec §4.H line 405 makes
#: DELIVER the authoritative emitter so ``started`` and the final
#: ``stage_complete`` book-end the thread in one write path.
RESEARCH_STARTED_TOPIC: str = "gnosis.research.started"

#: ``gnosis.embedding.ready`` — Phase 4 knowledge-indexed envelope.
#: Slice 4.9 registers the schema; Slice 4.10 lands the Qdrant upsert
#: and starts emitting the envelope from DELIVER's ``finally`` block
#: after the upsert is confirmed (spec §4.H line 427). Until then,
#: :func:`publish_embedding_ready` exists so downstream integration
#: tests can subscribe against a stable topic.
EMBEDDING_READY_TOPIC: str = "gnosis.embedding.ready"


async def publish_stage_complete(
    *,
    thread_id: str,
    scope_hash: str,
    stage: Literal["SCOPE", "SEARCH", "SYNTHESIZE", "VALIDATE", "CRITIQUE", "DELIVER"],
    status: Literal["COMPLETE", "ERROR"] = "COMPLETE",
    result_count: int | None = None,
) -> StageCompletePayload:
    """Publish :data:`STAGE_COMPLETE_TOPIC` for one pipeline stage.

    Returns the constructed payload so callers can log or assert against
    it (tests do; production code usually discards). ``emitted_at`` is
    stamped at publish time (UTC, tz-aware) so ``payload_version`` is
    the only knob a Slice-4.3 caller must decide — and Slice 4.3 pins it
    to 1 (the default).

    Args:
        thread_id: The ``research_threads.thread_id`` for this pipeline
            invocation.
        scope_hash: Frozen ``sha256`` of the ``ResearchScope`` produced
            by SCOPE.
        stage: Which pipeline stage completed (frozen to six values).
        status: ``COMPLETE`` (default) or ``ERROR``.
        result_count: Optional per-stage cardinality. SEARCH populates
            this with the number of :class:`SearchResult` rows produced
            after dedup + ranking (Slice 4.4 §4.D acceptance criterion
            #5). Stages with no natural cardinality leave it ``None``.
    """
    payload = StageCompletePayload(
        thread_id=thread_id,
        scope_hash=scope_hash,
        stage=stage,
        status=status,
        emitted_at=datetime.now(timezone.utc),
        result_count=result_count,
    )
    bus = get_event_bus()
    await bus.publish(STAGE_COMPLETE_TOPIC, payload.model_dump(mode="json"))
    return payload


async def publish_confidence_delta(
    *,
    thread_id: str,
    scope_hash: str,
    delta: float,
    rejection_fraction: float,
    gate_passed: bool,
    failure_mode: str = "",
) -> ConfidenceDeltaPayload:
    """Publish :data:`CONFIDENCE_DELTA_TOPIC` for the VALIDATE stage.

    Slice 4.6 emits exactly one envelope per VALIDATE invocation: on
    gate failure ``delta < 0`` and ``failure_mode="confidence_gate_triggered"``;
    on gate success we still emit (with ``delta == 0``) so S3-Governance
    can see the successful VALIDATE pass without polling. Later slices
    (4.7 CRITIQUE re-evaluation, 4.10 Forge veto) reuse this shim with
    their own ``failure_mode`` tags.

    Args:
        thread_id: The ``research_threads.thread_id`` for this pipeline
            invocation.
        scope_hash: Frozen ``sha256`` of the ``ResearchScope``.
        delta: Signed confidence delta in ``[-1.0, 1.0]``.
        rejection_fraction: ``failed_claims / total_claims`` at this
            call.
        gate_passed: Whether the 5% rejection gate passed.
        failure_mode: Short frozen tag identifying the trigger (empty
            string on success).

    Returns:
        The constructed :class:`ConfidenceDeltaPayload` for callers to
        assert against in tests.
    """
    payload = ConfidenceDeltaPayload(
        thread_id=thread_id,
        scope_hash=scope_hash,
        delta=delta,
        rejection_fraction=rejection_fraction,
        gate_passed=gate_passed,
        failure_mode=failure_mode,
        emitted_at=datetime.now(timezone.utc),
    )
    bus = get_event_bus()
    await bus.publish(CONFIDENCE_DELTA_TOPIC, payload.model_dump(mode="json"))
    return payload


async def publish_research_started(
    *,
    thread_id: str,
    raw_query: str,
    user_id: str = "",
) -> ResearchStartedPayload:
    """Publish :data:`RESEARCH_STARTED_TOPIC` — a new research thread opened.

    Slice 4.9 emits this exactly once per thread, from the DELIVER
    node (spec §4.H line 405 — DELIVER is the authoritative emitter
    so ``started`` and the final ``stage_complete`` book-end the
    thread in one write path).

    Args:
        thread_id: The ``research_threads.thread_id`` for the thread.
        raw_query: The user's natural-language question, verbatim.
        user_id: Opaque per-user id from the calling context. Empty
            string when the pipeline runs without a user (batch
            backfills, tests).

    Returns:
        The constructed :class:`ResearchStartedPayload` for tests to
        assert against.
    """
    payload = ResearchStartedPayload(
        thread_id=thread_id,
        raw_query=raw_query,
        user_id=user_id,
        emitted_at=datetime.now(timezone.utc),
    )
    bus = get_event_bus()
    await bus.publish(RESEARCH_STARTED_TOPIC, payload.model_dump(mode="json"))
    return payload


async def publish_embedding_ready(
    *,
    thread_id: str,
    claim_count: int,
    collection_name: str,
    model_id: str,
) -> EmbeddingReadyPayload:
    """Publish :data:`EMBEDDING_READY_TOPIC` — new claim vectors are searchable.

    Slice 4.9 registers the schema and provides this shim so the
    Slice 4.10 Qdrant integration can subscribe against a stable
    topic. Until Slice 4.10 lands the upsert, DELIVER does *not*
    call this shim (spec §4.H line 427 requires the event be emitted
    only after the Qdrant upsert is confirmed).

    Args:
        thread_id: The ``research_threads.thread_id`` for the thread.
        claim_count: How many claim embeddings were upserted. Zero-claim
            reports still emit with ``claim_count=0``.
        collection_name: Qdrant collection the embeddings were written
            to.
        model_id: Embedding model identifier used (consumers must
            re-embed with the same model to compare cosines).
    """
    payload = EmbeddingReadyPayload(
        thread_id=thread_id,
        claim_count=claim_count,
        collection_name=collection_name,
        model_id=model_id,
        emitted_at=datetime.now(timezone.utc),
    )
    bus = get_event_bus()
    await bus.publish(EMBEDDING_READY_TOPIC, payload.model_dump(mode="json"))
    return payload
