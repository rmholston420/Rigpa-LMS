"""Outbox → Valkey Streams relay worker (ADR-008).

Implements the dispatch half of the transactional outbox pattern: producers
write rows to :class:`~rigpa.core.events.models.EventsOutbox` inside their
domain transaction; this worker selects undispatched rows, pushes each
payload to the appropriate Valkey Stream via
:class:`~rigpa.core.events.valkey.ValkeyStreamsAdapter`, and stamps
``dispatched_at`` to mark completion.

Idempotency
───────────
The relay only selects rows ``WHERE dispatched_at IS NULL``. A crash between
``xadd`` and the ``dispatched_at`` update can therefore re-publish an event;
consumers MUST treat ``event_id`` as the dedup key. (At-least-once delivery
is a deliberate choice in ADR-008.)

The worker is implemented as a stateless ``dispatch_pending()`` coroutine
plus a thin ``run_relay_loop()`` driver — tests exercise the former
directly without needing to manage cancellation.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.events.models import EventsOutbox
from rigpa.core.events.valkey import ValkeyStreamsAdapter

__all__ = ["dispatch_pending", "run_relay_loop"]

log = logging.getLogger(__name__)


async def dispatch_pending(
    session: AsyncSession,
    adapter: ValkeyStreamsAdapter,
    *,
    batch_size: int = 100,
) -> int:
    """Push every undispatched outbox row to Valkey; stamp ``dispatched_at``.

    Returns the number of rows successfully dispatched in this invocation.
    Per-row errors are caught and logged so a single poison-pill row cannot
    block the rest of the batch — but the row's ``dispatched_at`` stays
    ``NULL`` so the next poll will retry.
    """
    stmt = (
        select(EventsOutbox)
        .where(EventsOutbox.dispatched_at.is_(None))
        .order_by(EventsOutbox.created_at)
        .limit(batch_size)
    )
    result = await session.execute(stmt)
    rows: list[EventsOutbox] = list(result.scalars().all())

    if not rows:
        return 0

    dispatched = 0
    for row in rows:
        try:
            payload_json = json.dumps(row.payload, default=str, sort_keys=True)
            await adapter.publish(str(row.stream), payload_json)
            await session.execute(
                update(EventsOutbox)
                .where(EventsOutbox.id == str(row.id))
                .values(dispatched_at=datetime.now(timezone.utc))
            )
            dispatched += 1
        except Exception as exc:  # noqa: BLE001 — log + continue
            log.error(
                "relay_dispatch_failed id=%s stream=%s error=%s",
                row.id,
                row.stream,
                exc,
            )

    await session.commit()
    log.debug("relay_dispatch_batch_complete dispatched=%d", dispatched)
    return dispatched


async def run_relay_loop(
    session_factory: "AsyncSessionFactory",
    adapter: ValkeyStreamsAdapter,
    *,
    poll_interval_seconds: float = 0.25,
    batch_size: int = 100,
    stop_event: asyncio.Event | None = None,
) -> None:
    """Poll the outbox in a loop until ``stop_event`` is set.

    A new :class:`AsyncSession` is opened per iteration so a long-lived
    relay never holds an idle DB connection between batches.
    """
    if stop_event is None:
        stop_event = asyncio.Event()

    while not stop_event.is_set():
        try:
            async with session_factory() as session:
                await dispatch_pending(session, adapter, batch_size=batch_size)
        except Exception as exc:  # noqa: BLE001
            log.error("relay_loop_iteration_failed error=%s", exc)

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=poll_interval_seconds)
        except asyncio.TimeoutError:
            continue


# Public type alias for the relay loop's session factory.
# Kept at module bottom to avoid a circular import on first read.
from typing import Callable, AsyncContextManager  # noqa: E402

AsyncSessionFactory = Callable[[], AsyncContextManager[AsyncSession]]
