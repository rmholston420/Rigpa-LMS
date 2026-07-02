"""``magi.member.replied`` — Phase 5 Magi council "one councillor answered" event.

Emitted once per councillor as each returns its sanitised claim during
fan-out (Slice 5.5 wires the emit site). Consumers use it to render
per-councillor progress in the live council view. Slice 5.2 freezes the
payload only; registration is deferred to Slice 5.5.

Schema version pinned at 1 per phase-05-magi-plugin.md.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["MemberRepliedPayload"]


class MemberRepliedPayload(BaseModel):
    """``magi.member.replied`` — a single councillor returned its claim.

    ADR-042 event schema. ``extra="forbid"`` catches typos in emitters
    before the envelope reaches the outbox. Carries only signal fields
    (confidence, latency) — the sanitised content travels in the
    ``CouncilResolution``, not on the bus.

    Attributes:
        council_id: The council invocation this reply belongs to.
            Correlates with the parent ``magi.council.started`` envelope.
        councillor_id: Which councillor produced the claim.
        confidence: The councillor's self-reported confidence in ``[0, 1]``.
        latency_ms: Wall-clock latency of the councillor's response, in
            milliseconds.
        evidence_ref_count: How many evidence references the claim cited.
            Zero when the councillor answered without attachments.
        emitted_at: Wall-clock timestamp (UTC, tz-aware) recorded at
            envelope creation.
        payload_version: ADR-042 payload schema version. Pinned to ``1``
            in Slice 5.2; bump on breaking payload changes.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    council_id: str = Field(min_length=1)
    councillor_id: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    latency_ms: float = Field(ge=0.0)
    evidence_ref_count: int = Field(default=0, ge=0)
    emitted_at: datetime
    payload_version: int = Field(default=1, ge=1)
