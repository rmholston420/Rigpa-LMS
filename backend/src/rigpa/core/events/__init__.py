"""rigpa.core.events — In-process bus (legacy) + S2 durable EventBus.

Two parallel APIs live here:

* :class:`EventBus` (legacy in-process pub/sub) is still the right tool for
  fire-and-forget handlers inside the same process. ``get_event_bus()``
  returns the shared singleton.

* :class:`KernelEventBus` is the S2 durable bus (ADR-008): it validates
  every envelope against the injected :class:`SchemaRegistry`, writes a
  transactional outbox row, and fans out to in-process subscribers.
  The :mod:`rigpa.core.events.relay` worker ships outbox rows to Valkey
  Streams via :class:`ValkeyStreamsAdapter`.
"""

from rigpa.core.events.bus import EventBus, get_event_bus
from rigpa.core.events.envelope import EventEnvelope
from rigpa.core.events.kernel_bus import KernelEventBus
from rigpa.core.events.schema_registry import SchemaRegistry, SchemaValidationError
from rigpa.core.events.types import *  # noqa: F401,F403 — re-export all event constants
from rigpa.core.events.valkey import (
    InMemoryStreamClient,
    StreamClient,
    ValkeyStreamsAdapter,
)

__all__ = [
    "EventBus",
    "EventEnvelope",
    "InMemoryStreamClient",
    "KernelEventBus",
    "SchemaRegistry",
    "SchemaValidationError",
    "StreamClient",
    "ValkeyStreamsAdapter",
    "get_event_bus",
]
