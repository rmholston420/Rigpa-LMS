"""``magi.council.started`` — Phase 5 Magi council "deliberation opened" event.

Emitted once per council invocation when the orchestrator fans a
:class:`CouncilRequest` out to the selected councillors (Slice 5.5 wires
the emit site). Consumers (VLifeOS live chat, APEX budget accounting) use
it to open a per-council audit window. Slice 5.2 freezes the payload only;
registration is deferred to Slice 5.5.

Schema version pinned at 1 per phase-05-magi-plugin.md.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["CouncilStartedPayload"]


class CouncilStartedPayload(BaseModel):
    """``magi.council.started`` — a council opened a new deliberation.

    ADR-042 event schema. ``extra="forbid"`` catches typos in emitters
    before the envelope reaches the outbox. ``strategy`` is a plain string
    (not the ``rigpa_magi`` enum) so the backend event contract stays
    independent of the plugin package (ADR-007).

    Attributes:
        council_id: Unique identifier for this council invocation.
            Correlates with the subsequent ``magi.member.replied`` and
            ``magi.council.resolved`` envelopes.
        thread_id: The conversation thread the council is deliberating on.
        strategy: The requested :class:`ResolutionStrategy` value name
            (e.g. ``"MAJORITY"``). Carried as a string for contract
            independence.
        councillor_ids: The councillors fanned out to for this council.
        emitted_at: Wall-clock timestamp (UTC, tz-aware) recorded at
            envelope creation.
        payload_version: ADR-042 payload schema version. Pinned to ``1``
            in Slice 5.2; bump on breaking payload changes.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    council_id: str = Field(min_length=1)
    thread_id: str = Field(min_length=1)
    strategy: str = Field(min_length=1, max_length=64)
    councillor_ids: list[str] = Field(default_factory=list)
    emitted_at: datetime
    payload_version: int = Field(default=1, ge=1)
