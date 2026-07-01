"""S2 durable EventBus — KernelEventBus (ADR-008).

Two-layer event bus:

1. **Durable layer.** :meth:`publish` validates the envelope against the
   injected :class:`~rigpa.core.events.schema_registry.SchemaRegistry`,
   then writes a row to :class:`~rigpa.core.events.models.EventsOutbox`
   *inside the caller's transaction* if a session is passed, or in a new
   session opened from ``session_factory`` otherwise. A separate relay
   worker (:mod:`rigpa.core.events.relay`) ships outbox rows to Valkey
   Streams asynchronously.

2. **In-process fan-out.** After the outbox write, the envelope is also
   pushed onto any local :class:`asyncio.Queue` subscribers via
   :meth:`subscribe`. This is best-effort — handlers running in the same
   process see events immediately without round-tripping through Valkey.

The legacy in-process :class:`~rigpa.core.events.bus.EventBus` is
unchanged and remains the supported low-overhead pub/sub for handlers
inside the same process (`get_event_bus()`); :class:`KernelEventBus` is
the durable cross-domain bus introduced for Phase 1.
"""

from __future__ import annotations

import asyncio
import logging
from typing import AsyncContextManager, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.events.envelope import EventEnvelope
from rigpa.core.events.models import EventsOutbox
from rigpa.core.events.schema_registry import SchemaRegistry

__all__ = ["KernelEventBus", "SessionFactory"]

log = logging.getLogger(__name__)

SessionFactory = Callable[[], AsyncContextManager[AsyncSession]]


class KernelEventBus:
    """Two-layer event bus: outbox + in-process fan-out (ADR-008)."""

    def __init__(
        self,
        session_factory: SessionFactory,
        registry: SchemaRegistry,
    ) -> None:
        self._session_factory = session_factory
        self._registry = registry
        self._local_subscribers: dict[str, list[asyncio.Queue[EventEnvelope]]] = {}

    # --- publishing --------------------------------------------------------

    async def publish(
        self,
        envelope: EventEnvelope,
        *,
        session: AsyncSession | None = None,
    ) -> None:
        """Publish an event.

        1. Validate ``envelope`` against :class:`SchemaRegistry`.
        2. Insert into ``events_outbox`` (caller's session or a new one).
        3. Fan out to in-process subscribers.

        If ``session`` is provided the caller owns the transaction; the
        outbox row commits when *they* commit (transactional outbox).
        If ``session`` is ``None`` the bus opens a session via
        ``session_factory`` and commits immediately.
        """
        # 1. Schema validation FIRST — never write a malformed event to the outbox.
        self._registry.validate(envelope)

        row = EventsOutbox(
            stream=envelope.event_type,
            payload=envelope.model_dump(mode="json"),
            schema_version=envelope.schema_version,
        )

        if session is not None:
            # Caller-managed transaction; do NOT commit.
            session.add(row)
        else:
            async with self._session_factory() as own_session:
                own_session.add(row)
                await own_session.commit()

        # 2. In-process fan-out (best-effort, no durability guarantee).
        for queue in self._local_subscribers.get(envelope.event_type, []):
            try:
                queue.put_nowait(envelope)
            except asyncio.QueueFull:
                log.warning(
                    "kernel_bus_local_queue_full event_type=%s",
                    envelope.event_type,
                )

    # --- subscribing -------------------------------------------------------

    def subscribe(self, event_type: str, *, maxsize: int = 0) -> asyncio.Queue[EventEnvelope]:
        """Register an in-process subscriber for ``event_type``.

        Returns a fresh :class:`asyncio.Queue` that will receive every
        envelope published with the matching ``event_type`` *in this
        process*. For cross-process delivery, consume the Valkey Stream
        directly via :class:`~rigpa.core.events.valkey.ValkeyStreamsAdapter`.
        """
        queue: asyncio.Queue[EventEnvelope] = asyncio.Queue(maxsize=maxsize)
        self._local_subscribers.setdefault(event_type, []).append(queue)
        return queue

    def unsubscribe(self, event_type: str, queue: asyncio.Queue[EventEnvelope]) -> None:
        """Detach a previously-subscribed queue. Silent on unknown queues."""
        subs = self._local_subscribers.get(event_type)
        if subs is None:
            return
        try:
            subs.remove(queue)
        except ValueError:
            pass

    # --- introspection -----------------------------------------------------

    @property
    def registry(self) -> SchemaRegistry:
        """Expose the schema registry for tests and the kernel boot path."""
        return self._registry

    def local_subscriber_count(self, event_type: str) -> int:
        return len(self._local_subscribers.get(event_type, []))
