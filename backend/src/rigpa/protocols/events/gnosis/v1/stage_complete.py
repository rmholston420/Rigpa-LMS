"""``gnosis.research.stage_complete`` — Phase 4 Gnosis research pipeline event.

Emitted by every stage of the Gnosis research pipeline
(``SCOPE → SEARCH → SYNTHESIZE → VALIDATE → CRITIQUE → DELIVER``, per
``phase-04-gnosis-plugin.md`` §4). Slice 4.3 wires the SCOPE stage; later
slices flip ``stage`` to their own value. All stages share this envelope
so the S2 :class:`~rigpa.core.events.schema_registry.SchemaRegistry` has
exactly one registration for the topic.

Note: the "Gnosis research pipeline" is distinct from the ADR-030
platform-wide six-stage epistemic pipeline
(``ENCOUNTER → RECOGNIZE → ARCHITECT → BUILD → VALIDATE → LEVEL UP``);
see ``phase-04-reconciliation.md`` D14 for the naming discipline.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["StageCompletePayload"]


#: Frozen stage identifiers per phase-04-gnosis-plugin.md §4.
_STAGE = Literal["SCOPE", "SEARCH", "SYNTHESIZE", "VALIDATE", "CRITIQUE", "DELIVER"]

#: Stage completion status. ``COMPLETE`` is the happy path; ``ERROR`` lets
#: consumers distinguish a stage that ran-and-failed from one that was
#: never attempted (no event).
_STATUS = Literal["COMPLETE", "ERROR"]


class StageCompletePayload(BaseModel):
    """``gnosis.research.stage_complete`` — one stage of the pipeline finished.

    ADR-042 event schema. ``extra="forbid"`` catches typos in emitters
    before the envelope reaches the outbox.

    Attributes:
        thread_id: The ``research_threads.thread_id`` for this pipeline
            invocation. Consumers can correlate stage-by-stage events
            against a single research thread.
        scope_hash: Canonical ``sha256`` of the ``ResearchScope`` produced
            by SCOPE. Downstream stages carry the same hash so a change
            in scope forces a fresh thread.
        stage: Which pipeline stage completed. Frozen to the six
            phase-04 stage names.
        status: ``COMPLETE`` (happy path) or ``ERROR`` (stage ran and
            failed). Successful stages emit exactly one event with
            ``status=COMPLETE``.
        emitted_at: Wall-clock timestamp (UTC, tz-aware) recorded at
            envelope creation. Not the same as ``EventEnvelope.occurred_at``
            because Slice 4.4+ may replay stages from durable state.
        result_count: Optional per-stage cardinality — SEARCH sets this
            to the number of :class:`SearchResult` rows produced after
            dedup + ranking (Slice 4.4 §4.D acceptance criterion #5).
            Stages with no natural cardinality leave it ``None``.
            Adding the field with a ``None`` default preserves
            payload_version=1 compatibility — pre-Slice-4.4 consumers
            simply ignore it (``extra="forbid"`` guards emitters, not
            consumers).
        payload_version: ADR-042 payload schema version. Slice 4.3 pins
            ``1``; bump on breaking payload changes.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    thread_id: str = Field(min_length=1, description="research_threads.thread_id")
    scope_hash: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
        description="sha256 hex digest of the frozen ResearchScope",
    )
    stage: _STAGE
    status: _STATUS = "COMPLETE"
    emitted_at: datetime
    result_count: int | None = Field(default=None, ge=0)
    payload_version: int = Field(default=1, ge=1)
