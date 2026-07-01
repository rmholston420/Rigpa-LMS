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
from rigpa.protocols.events.gnosis.v1 import StageCompletePayload
from rigpa.protocols.events.kernel.v1 import KernelBootPayload, KernelDegradedPayload
from rigpa.protocols.events.meditation.v1 import MeditationStateChangedPayload

__all__ = [
    "BOOTSTRAP_SCHEMAS",
    "GNOSIS_SCHEMAS",
    "ConstitutionAmendedPayload",
    "IntentionApprovedPayload",
    "IntentionProposedPayload",
    "KernelBootPayload",
    "KernelDegradedPayload",
    "MeditationStateChangedPayload",
    "ResourceDepletedPayload",
    "StageCompletePayload",
    "register_bootstrap",
    "register_gnosis",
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
#: adds ``gnosis.research.stage_complete``; later Phase-4 slices append
#: additional gnosis events here.
GNOSIS_SCHEMAS: dict[str, type] = {
    "gnosis.research.stage_complete": StageCompletePayload,
}


def register_gnosis(registry: SchemaRegistry) -> None:
    """Register all Gnosis domain event schemas with ``registry``.

    Called by ``GnosisPlugin.startup`` so the SCOPE stage can publish
    ``gnosis.research.stage_complete`` without violating ADR-042
    (bus rejects unregistered envelopes).
    """
    for event_type, schema in GNOSIS_SCHEMAS.items():
        registry.register(event_type, schema)
