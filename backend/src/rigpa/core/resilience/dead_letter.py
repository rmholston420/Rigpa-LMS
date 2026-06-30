"""Dead-letter queue (migrated from the legacy Forge-precursor dead_letter_service.py).

Provides an in-process DLQ.  For production use, wire the ``on_dead``
callback to a persistent store or message broker.

Test contract
-------------
``DeadLetterItem`` uses keyword args ``id``, ``payload``, ``reason``.
``DeadLetterQueue`` is constructed with ``name`` and ``max_size``.
Public API: ``enqueue(item)``, ``dequeue() -> item | None``, ``size() -> int``.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Awaitable, Optional

logger = logging.getLogger(__name__)


@dataclass
class DeadLetterItem:
    """A single dead-letter entry.

    Parameters
    ----------
    id:
        Unique identifier for this item.
    payload:
        The original message/object that failed.
    reason:
        Human-readable failure description.
    failed_at:
        UTC timestamp of failure (defaults to now).
    attempts:
        Number of processing attempts made.
    tags:
        Arbitrary key/value metadata.
    """

    id: str
    payload: Any
    reason: str
    failed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    attempts: int = 1
    tags: dict[str, str] = field(default_factory=dict)


class DeadLetterQueue:
    """Async dead-letter queue.

    Parameters
    ----------
    name:
        Human-readable label used for logging.
    max_size:
        Maximum items held in memory.  ``0`` means unlimited.
        Enqueueing beyond this limit raises ``OverflowError``.
    on_dead:
        Optional async callback invoked for each item added.
    """

    def __init__(
        self,
        name: str = "dlq",
        max_size: int = 0,
        on_dead: Optional[Callable[[DeadLetterItem], Awaitable[None]]] = None,
    ) -> None:
        self.name = name
        self._max_size = max_size
        self._queue: asyncio.Queue[DeadLetterItem] = asyncio.Queue(
            maxsize=max_size if max_size > 0 else 0
        )
        self._on_dead = on_dead

    async def enqueue(
        self,
        item: DeadLetterItem,
    ) -> None:
        """Enqueue a dead-letter item.

        Raises
        ------
        OverflowError
            When the queue is full (max_size > 0 and queue is at capacity).
        """
        if self._max_size > 0 and self._queue.qsize() >= self._max_size:
            raise OverflowError(
                f"DeadLetterQueue '{self.name}' is full "
                f"({self._max_size} items max); item dropped: {item.reason}"
            )
        try:
            self._queue.put_nowait(item)
        except asyncio.QueueFull:
            raise OverflowError(
                f"DeadLetterQueue '{self.name}' is full; item dropped: {item.reason}"
            )
        logger.warning("DLQ '%s': enqueued item id=%s reason=%s", self.name, item.id, item.reason)
        if self._on_dead:
            await self._on_dead(item)

    async def dequeue(self) -> Optional[DeadLetterItem]:
        """Return the next item without blocking, or ``None`` if empty."""
        try:
            return self._queue.get_nowait()
        except asyncio.QueueEmpty:
            return None

    def size(self) -> int:
        """Current number of items in the queue."""
        return self._queue.qsize()

    def empty(self) -> bool:
        return self._queue.empty()

    # ── Legacy compatibility shims (for code that still uses put/get) ─────────

    async def put(
        self,
        payload: Any,
        reason: str,
        *,
        attempts: int = 1,
        tags: Optional[dict[str, str]] = None,
        item_id: str = "",
    ) -> None:
        """Legacy helper — constructs a DeadLetterItem and enqueues it."""
        import uuid
        item = DeadLetterItem(
            id=item_id or str(uuid.uuid4()),
            payload=payload,
            reason=reason,
            attempts=attempts,
            tags=tags or {},
        )
        await self.enqueue(item)

    def get_nowait(self) -> DeadLetterItem:
        return self._queue.get_nowait()

    @property
    def qsize(self) -> int:
        return self._queue.qsize()
