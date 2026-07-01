"""``gnosis.confidence.delta`` — Phase 4 Gnosis VALIDATE-stage event.

Emitted by the VALIDATE stage (Slice 4.6) when the 5% rejection gate
triggers a confidence-level change on the research thread. ``delta`` is
signed: negative when the gate fails (confidence dropped from the
implicit 1.0 baseline by the rejection fraction), positive/zero when
VALIDATE re-affirms the synthesis (reserved for post-CRITIQUE re-
evaluation in Slice 4.7).

Distinct topic (not ``gnosis.research.stage_complete``) because
consumers of confidence-delta events are S3-Governance / APEX
Intention accounting (Slice 4.11+), which subscribe to signal-only
changes on the epistemic budget — they do not care about SCOPE /
SEARCH / SYNTHESIZE completion envelopes.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ConfidenceDeltaPayload"]


class ConfidenceDeltaPayload(BaseModel):
    """``gnosis.confidence.delta`` — VALIDATE confidence-gate signal.

    Attributes:
        thread_id: The ``research_threads.thread_id`` this delta applies
            to.
        scope_hash: Frozen ``sha256`` of the :class:`ResearchScope` for
            correlation with matching ``stage_complete`` envelopes.
        delta: Signed change in the thread's confidence score.
            Negative when the 5% rejection gate fails; zero (or
            positive) when VALIDATE re-affirms the synthesis. Bounded
            to ``[-1.0, 1.0]``.
        rejection_fraction: ``failed_claims / total_claims`` at the
            moment the event was emitted. Present for downstream logs
            even when ``delta == 0``.
        gate_passed: Whether the 5% rejection gate passed. Redundant
            with ``sign(delta)`` today but kept explicit so consumers
            do not have to reason about the sign convention.
        failure_mode: Short frozen tag identifying the trigger. Slice
            4.6 emits ``"confidence_gate_triggered"`` on failure and
            ``""`` on success. Kept as a plain string so Slice 4.7's
            ``"critique_escalation"`` and Slice 4.10's
            ``"forge_veto"`` can reuse the same schema.
        emitted_at: Wall-clock timestamp (UTC, tz-aware) recorded at
            envelope creation.
        payload_version: ADR-042 payload schema version. Slice 4.6 pins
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
    delta: float = Field(ge=-1.0, le=1.0)
    rejection_fraction: float = Field(ge=0.0, le=1.0)
    gate_passed: bool
    failure_mode: str = Field(default="", max_length=64)
    emitted_at: datetime
    payload_version: int = Field(default=1, ge=1)
