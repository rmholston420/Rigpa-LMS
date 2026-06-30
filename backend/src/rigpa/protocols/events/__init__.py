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
from rigpa.protocols.events.kernel.v1 import KernelBootPayload, KernelDegradedPayload
from rigpa.protocols.events.meditation.v1 import MeditationStateChangedPayload

__all__ = [
    "BOOTSTRAP_SCHEMAS",
    "ConstitutionAmendedPayload",
    "IntentionApprovedPayload",
    "IntentionProposedPayload",
    "KernelBootPayload",
    "KernelDegradedPayload",
    "MeditationStateChangedPayload",
    "ResourceDepletedPayload",
    "register_bootstrap",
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
