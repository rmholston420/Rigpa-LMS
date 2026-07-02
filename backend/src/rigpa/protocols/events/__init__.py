"""rigpa.protocols.events — Pydantic v2 schemas for the S2 EventBus.

Each owning domain has its own sub-package, versioned by directory
(e.g. ``rigpa.protocols.events.kernel.v1``). The :func:`register_bootstrap`
helper registers the seven Phase 1 bootstrap schemas with a
:class:`~rigpa.core.events.schema_registry.SchemaRegistry`.
"""

from __future__ import annotations

from rigpa.core.events.schema_registry import SchemaRegistry
from rigpa.protocols.events.apex.v1 import (
    IntentionApprovedPayload,
    IntentionProposedPayload,
    ResourceDepletedPayload,
)
from rigpa.protocols.events.constitution.v1 import ConstitutionAmendedPayload
from rigpa.protocols.events.gnosis.v1 import (
    ConfidenceDeltaPayload,
    EmbeddingReadyPayload,
    ResearchStartedPayload,
    StageCompletePayload,
)
from rigpa.protocols.events.kernel.v1 import KernelBootPayload, KernelDegradedPayload
from rigpa.protocols.events.magi.v1 import (
    CouncilResolvedPayload,
    CouncilStartedPayload,
    MemberRepliedPayload,
    MessageSentPayload,
)
from rigpa.protocols.events.meditation.v1 import MeditationStateChangedPayload

__all__ = [
    "BOOTSTRAP_SCHEMAS",
    "GNOSIS_SCHEMAS",
    "MAGI_SCHEMAS",
    "ConfidenceDeltaPayload",
    "ConstitutionAmendedPayload",
    "CouncilResolvedPayload",
    "CouncilStartedPayload",
    "EmbeddingReadyPayload",
    "IntentionApprovedPayload",
    "IntentionProposedPayload",
    "KernelBootPayload",
    "KernelDegradedPayload",
    "MeditationStateChangedPayload",
    "MemberRepliedPayload",
    "MessageSentPayload",
    "ResearchStartedPayload",
    "ResourceDepletedPayload",
    "StageCompletePayload",
    "register_bootstrap",
    "register_gnosis",
    "register_magi",
]


#: Canonical mapping of ``event_type`` → payload schema for Phase 1 bootstrap.
BOOTSTRAP_SCHEMAS: dict[str, type] = {
    "kernel.boot": KernelBootPayload,
    "kernel.degraded": KernelDegradedPayload,
    "apex.intention.proposed": IntentionProposedPayload,
    "apex.intention.approved": IntentionApprovedPayload,
    "apex.resource.depleted": ResourceDepletedPayload,
    "meditation.state.changed": MeditationStateChangedPayload,
    "constitution.amended": ConstitutionAmendedPayload,
}


def register_bootstrap(registry: SchemaRegistry) -> None:
    """Register all seven Phase 1 bootstrap event schemas with ``registry``."""
    for event_type, schema in BOOTSTRAP_SCHEMAS.items():
        registry.register(event_type, schema)


#: Gnosis domain event schemas registered from Phase 4 onward. Slice 4.3
#: adds ``gnosis.research.stage_complete``; Slice 4.6 adds
#: ``gnosis.confidence.delta`` (registered here in Slice 4.9 alongside
#: the two new envelopes to consolidate the mapping); Slice 4.9 adds
#: ``gnosis.research.started`` and ``gnosis.embedding.ready``.
GNOSIS_SCHEMAS: dict[str, type] = {
    "gnosis.research.stage_complete": StageCompletePayload,
    "gnosis.confidence.delta": ConfidenceDeltaPayload,
    "gnosis.research.started": ResearchStartedPayload,
    "gnosis.embedding.ready": EmbeddingReadyPayload,
}


def register_gnosis(registry: SchemaRegistry) -> None:
    """Register all Gnosis domain event schemas with ``registry``.

    Called by ``GnosisPlugin.startup`` so the SCOPE stage can publish
    ``gnosis.research.stage_complete`` without violating ADR-042
    (bus rejects unregistered envelopes).
    """
    for event_type, schema in GNOSIS_SCHEMAS.items():
        registry.register(event_type, schema)


#: Magi domain event schemas registered from Phase 5 onward. Slice 5.2
#: froze the four council payload contracts; Slice 5.5 wires the emit
#: sites (``ModelCouncil`` fan-out/resolve + the SSE route) and registers
#: them here so the council publish path passes ADR-042 validation.
MAGI_SCHEMAS: dict[str, type] = {
    "magi.council.started": CouncilStartedPayload,
    "magi.member.replied": MemberRepliedPayload,
    "magi.council.resolved": CouncilResolvedPayload,
    "magi.message.sent": MessageSentPayload,
}


def register_magi(registry: SchemaRegistry) -> None:
    """Register all Magi domain event schemas with ``registry``.

    Called by ``MagiPlugin.startup`` so the council orchestrator can
    publish ``magi.council.started`` / ``magi.member.replied`` /
    ``magi.council.resolved`` / ``magi.message.sent`` without violating
    ADR-042 (the durable bus rejects unregistered envelopes).
    """
    for event_type, schema in MAGI_SCHEMAS.items():
        registry.register(event_type, schema)
