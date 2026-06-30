"""Canonical event envelope for the S2 durable EventBus (ADR-008, ADR-042).

Every event published through :class:`~rigpa.core.events.kernel_bus.KernelEventBus`
flows as an :class:`EventEnvelope`. The envelope carries provenance + a
versioned ``payload`` validated against the
:class:`~rigpa.core.events.schema_registry.SchemaRegistry` before the
transactional outbox row is written.

The shape is intentionally minimal — no producer/consumer-specific fields
live here. Cross-domain telemetry (trace_id, span_id) is layered in via
the observability pipeline (Group J) and not part of the envelope contract.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["EventEnvelope"]


class EventEnvelope(BaseModel):
    """Canonical event envelope for all cross-domain events (ADR-008, ADR-042)."""

    model_config = ConfigDict(extra="forbid", frozen=False)

    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    event_type: str = Field(min_length=1, description="e.g. 'kernel.boot'")
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    producer_plugin: str = Field(min_length=1, description="domain or plugin name")
    schema_version: str = Field(default="v1", min_length=1)
    payload: dict[str, Any] = Field(default_factory=dict)
