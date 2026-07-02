"""``magi.message.sent`` — Phase 5 Magi "final message delivered" event.

Emitted once per council after the resolved content has been streamed
back to the caller (Slice 5.5 wires the emit site, chunking a completed
``LLMResponse.content`` per reconciliation D5 — there is no native token
stream). Consumers use it to close the live chat turn and account the
message against the attention proxy. Slice 5.2 freezes the payload only;
registration is deferred to Slice 5.5.

Schema version pinned at 1 per phase-05-magi-plugin.md.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["MessageSentPayload"]


class MessageSentPayload(BaseModel):
    """``magi.message.sent`` — the resolved council message reached the caller.

    ADR-042 event schema. ``extra="forbid"`` catches typos in emitters
    before the envelope reaches the outbox.

    Attributes:
        council_id: The council invocation whose resolution was delivered.
            Correlates with the parent ``magi.council.started`` envelope.
        thread_id: The conversation thread the message was sent on.
        content_length: Character length of the delivered message. Zero
            when the council produced an empty resolution.
        emitted_at: Wall-clock timestamp (UTC, tz-aware) recorded at
            envelope creation.
        payload_version: ADR-042 payload schema version. Pinned to ``1``
            in Slice 5.2; bump on breaking payload changes.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    council_id: str = Field(min_length=1)
    thread_id: str = Field(min_length=1)
    content_length: int = Field(default=0, ge=0)
    emitted_at: datetime
    payload_version: int = Field(default=1, ge=1)
