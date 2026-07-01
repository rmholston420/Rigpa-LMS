"""``gnosis.research.started`` — Phase 4 Gnosis pipeline "thread opened" event.

Emitted exactly once per research thread, at the top of the SCOPE stage
(or wherever the pipeline is invoked). Consumers (e.g. VLifeOS live
dashboard, APEX budget accounting) use it to open a per-thread audit
window. Slice 4.9 introduces the payload and registers it in the
:data:`GNOSIS_SCHEMAS` mapping; the emit-site lands with the DELIVER
stage in the same slice (per spec §4.H line 405 — DELIVER is the
authoritative emitter for both ``started`` and the final ``stage_complete``
so the two envelopes book-end the thread).

Schema version pinned at 1.0.0 per phase-04-gnosis-plugin.md §6
(line 636).
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ResearchStartedPayload"]


class ResearchStartedPayload(BaseModel):
    """``gnosis.research.started`` — the pipeline opened a new thread.

    ADR-042 event schema. ``extra="forbid"`` catches typos in emitters
    before the envelope reaches the outbox.

    Attributes:
        thread_id: The ``research_threads.thread_id`` for this pipeline
            invocation. Correlates with subsequent ``stage_complete`` /
            ``embedding.ready`` envelopes.
        raw_query: The user's natural-language question, unchanged.
            Consumers (audit, live dashboard) render it verbatim.
        user_id: Opaque per-user identifier from the calling context.
            Empty string when the pipeline is invoked without a user
            (batch backfills, test fixtures).
        emitted_at: Wall-clock timestamp (UTC, tz-aware) recorded at
            envelope creation.
        payload_version: ADR-042 payload schema version. Pinned to
            ``1`` in Slice 4.9; bump on breaking payload changes.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    thread_id: str = Field(min_length=1, description="research_threads.thread_id")
    raw_query: str = Field(min_length=1, max_length=8000)
    user_id: str = Field(default="", max_length=128)
    emitted_at: datetime
    payload_version: int = Field(default=1, ge=1)
