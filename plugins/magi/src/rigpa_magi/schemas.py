"""Pydantic v2 data contracts for the Magi council (Slice 5.2).

This module is the frozen schema surface consumed by the council
orchestrator (Slice 5.5), the resolution strategies (Slice 5.4) and the
sandbox/governance seam (Slice 5.3). Slice 5.2 ships the contracts only —
no orchestration, no persistence (ADR-007: events-only cross-plugin
coupling; persistence lands in Slice 5.9).

All models are immutable (``ConfigDict(frozen=True)``): councillor rosters
and council transcripts are value objects that must not mutate once
constructed, so downstream consumers can cache and compare them safely.
"""

from __future__ import annotations

# datetime must stay a runtime import: Pydantic v2 resolves field
# annotations at model-build time even under ``from __future__ import
# annotations``, so a TYPE_CHECKING-only import would break PolicySnapshot.
from datetime import datetime  # noqa: TC003
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ResolutionStrategy(StrEnum):
    """How a council reconciles its councillors' claims into one resolution.

    Enum only in Slice 5.2 — the concrete reconciliation implementations
    land in Slice 5.4. ``ARBITER`` has no arbiter role in the 3-persona
    seed roster, so it degrades to ``MAJORITY`` in Slice 5.4.
    """

    UNANIMOUS = "UNANIMOUS"
    MAJORITY = "MAJORITY"
    WEIGHTED = "WEIGHTED"
    FIRST_HIGH_CONFIDENCE = "FIRST_HIGH_CONFIDENCE"
    ARBITER = "ARBITER"


class EvidenceAttachment(BaseModel):
    """A Gnosis evidence bundle attached to a council request.

    Sourced from the Gnosis research pipeline (wired in Slice 5.7 over the
    ``gnosis.research.*`` topics). Slice 5.2 defines the shape only.
    """

    model_config = ConfigDict(frozen=True)

    gnosis_report_id: str
    summary: str
    citations: list[str] = Field(default_factory=list)


class MagiCouncillor(BaseModel):
    """A single councillor persona seated on the Magi council.

    Populated from ``seeds/default_councillors.yaml`` at plugin startup
    (in-memory roster; persistence is Slice 5.9).
    """

    model_config = ConfigDict(frozen=True)

    id: str
    model: str
    system_prompt: str
    # Relative influence multiplier for the WEIGHTED resolution strategy
    # (Slice 5.4) — NOT a probability, so values >1 are valid (e.g. the
    # ethicist's 1.2 ethos weighting). Only the non-negative floor is enforced.
    weight: float = Field(ge=0)
    role: str
    tools: list[str] = Field(default_factory=list)
    memory_pointer: str | None = None
    enabled: bool = True


class CouncilRequest(BaseModel):
    """A user message fanned out to a subset of the council.

    ``councillor_ids`` selects which seated councillors deliberate;
    ``strategy`` fixes how their claims are reconciled (Slice 5.4).
    """

    model_config = ConfigDict(frozen=True)

    thread_id: str
    user_message: str
    strategy: ResolutionStrategy
    councillor_ids: list[str]
    context_attachments: list[EvidenceAttachment] = Field(default_factory=list)


class CouncillorClaim(BaseModel):
    """One councillor's sanitised response to a :class:`CouncilRequest`.

    ``CouncillorClaim`` is the standardised spelling — the aspirational
    spec carried the typos ``CouncillerClaim`` / ``CouncilllorClaim``.
    """

    model_config = ConfigDict(frozen=True)

    councillor_id: str
    sanitised_content: str
    confidence: float = Field(ge=0, le=1)
    evidence_refs: list[str] = Field(default_factory=list)
    latency_ms: float


class CouncilResolution(BaseModel):
    """The council's reconciled answer for one :class:`CouncilRequest`."""

    model_config = ConfigDict(frozen=True)

    council_id: str
    strategy_used: ResolutionStrategy
    resolved_content: str
    dissent_summary: str | None
    evidence_refs: list[str] = Field(default_factory=list)


class ToneDirective(BaseModel):
    """Pacing / style guidance applied to a council response.

    ``meditation_state`` is sourced from the ``meditation.state.changed``
    event's ``new_state`` field (the mapping lands in Slice 5.6).
    """

    model_config = ConfigDict(frozen=True)

    meditation_state: str | None
    pacing_modifier: float = 1.0
    style_hint: str = ""


class PolicySnapshot(BaseModel):
    """A governance-neutral policy snapshot bound to a council decision.

    Uses ``policy_text`` (Cedar dropped per reconciliation D4).
    """

    model_config = ConfigDict(frozen=True)

    version: str
    policy_text: str
    loaded_at: datetime
