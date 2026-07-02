"""``magi.council.resolved`` — Phase 5 Magi council "deliberation closed" event.

Emitted once per council when the resolution strategy (Slice 5.4) has
reconciled the councillors' claims into a single
:class:`CouncilResolution` (Slice 5.5 wires the emit site). It book-ends
the ``magi.council.started`` envelope. Slice 5.2 freezes the payload only;
registration is deferred to Slice 5.5.

Schema version pinned at 1 per phase-05-magi-plugin.md.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["CouncilResolvedPayload"]


class CouncilResolvedPayload(BaseModel):
    """``magi.council.resolved`` — the council produced a final resolution.

    ADR-042 event schema. ``extra="forbid"`` catches typos in emitters
    before the envelope reaches the outbox. ``strategy_used`` is a plain
    string (not the ``rigpa_magi`` enum) so the backend event contract
    stays independent of the plugin package (ADR-007).

    Attributes:
        council_id: The council invocation this resolution closes.
            Correlates with the parent ``magi.council.started`` envelope.
        thread_id: The conversation thread the council deliberated on.
        strategy_used: The :class:`ResolutionStrategy` value name actually
            applied (e.g. ``"MAJORITY"``). May differ from the requested
            strategy when a strategy degrades (e.g. ``ARBITER`` →
            ``MAJORITY`` on the 3-persona seed roster).
        has_dissent: Whether the resolution recorded a dissent summary.
        evidence_ref_count: How many evidence references the resolution
            cited.
        emitted_at: Wall-clock timestamp (UTC, tz-aware) recorded at
            envelope creation.
        payload_version: ADR-042 payload schema version. Pinned to ``1``
            in Slice 5.2; bump on breaking payload changes.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    council_id: str = Field(min_length=1)
    thread_id: str = Field(min_length=1)
    strategy_used: str = Field(min_length=1, max_length=64)
    has_dissent: bool = False
    evidence_ref_count: int = Field(default=0, ge=0)
    emitted_at: datetime
    payload_version: int = Field(default=1, ge=1)
