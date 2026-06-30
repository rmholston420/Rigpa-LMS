"""rigpa.core.events.models — Durable EventBus ORM (Group C — Slice 1.C1).

Two tables underpin the S2 durable EventBus (ADR-008):

* :class:`EventsOutbox` — the transactional outbox. Domain code writes events
  here *within the same transaction* as the business mutation. A separate relay
  worker (Group E) polls undispatched rows and publishes them to Valkey
  Streams, then stamps ``dispatched_at``.
* :class:`EventSubscriptions` — bookkeeping for stream consumers. Each
  (subscriber, stream) pair tracks the last-seen Valkey stream entry id so a
  restarted consumer can resume.

The ORM shape MUST stay in lock-step with the
``0001_kernel_bootstrap`` Alembic migration; both are derived from spec
§4 Slice 1.C1 / §5 Slice 1.E1.
"""

from __future__ import annotations

import uuid

from sqlalchemy import JSON, Column, DateTime, String, UniqueConstraint, func

from rigpa.db.base import Base

__all__ = ["EventsOutbox", "EventSubscriptions"]


class EventsOutbox(Base):
    """Transactional outbox row (ADR-008).

    Producers INSERT rows alongside their domain write. The relay worker
    selects ``WHERE dispatched_at IS NULL ORDER BY created_at`` and publishes
    to Valkey Streams, then stamps ``dispatched_at`` to mark complete.
    """

    __tablename__ = "events_outbox"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    stream = Column(String(128), nullable=False, index=True)
    payload = Column(JSON, nullable=False)
    schema_version = Column(String(16), nullable=False, server_default="v1")
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    dispatched_at = Column(DateTime(timezone=True), nullable=True)


class EventSubscriptions(Base):
    """Per-(subscriber, stream) cursor for durable consumers (ADR-008)."""

    __tablename__ = "event_subscriptions"
    __table_args__ = (
        UniqueConstraint("subscriber", "stream", name="uq_event_subscriptions_pair"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    subscriber = Column(String(128), nullable=False)
    stream = Column(String(128), nullable=False)
    last_seen_id = Column(String(64), nullable=True)
