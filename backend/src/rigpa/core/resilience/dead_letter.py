"""Dead-letter queue — migrated from tektos/dead_letter_service.py.

Provides an in-process DLQ backed by an asyncio.Queue.  For production
use, wire the ``on_dead`` callback to a persistent store or message broker.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Awaitable

logger = logging.getLogger(__name__)


@dataclass
class DeadLetterItem:
    payload: Any
    reason: str
    failed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    attempts: int = 1
    tags: dict[str, str] = field(default_factory=dict)


class DeadLetterQueue:
    """Async dead-letter queue.

    Parameters
    ----------
    maxsize:
        Maximum items held in memory.  ``0`` means unlimited.
    on_dead:
        Optional async callback invoked for each item added to the DLQ.
    """

    def __init__(
        self,
        maxsize: int = 0,
        on_dead: Callable[[DeadLetterItem], Awaitable[None]] | None = None,
    ) -> None:
        self._queue: asyncio.Queue[DeadLetterItem] = asyncio.Queue(maxsize=maxsize)
        self._on_dead = on_dead

    async def put(
        self,
        payload: Any,
        reason: str,
        *,
        attempts: int = 1,
        tags: dict[str, str] | None = None,
    ) -> None:
        """Enqueue a dead-letter item."""
        item = DeadLetterItem(
            payload=payload,
            reason=reason,
            attempts=attempts,
            tags=tags or {},
        )
        try:
            self._queue.put_nowait(item)
        except asyncio.QueueFull:
            logger.error("DeadLetterQueue full — item dropped: %s", reason)
            return
        logger.warning("DLQ: enqueued dead-letter item (reason=%s)", reason)
        if self._on_dead:
            await self._on_dead(item)

    async def get(self) -> DeadLetterItem:
        return await self._queue.get()

    def get_nowait(self) -> DeadLetterItem:
        return self._queue.get_nowait()

    @property
    def qsize(self) -> int:
        return self._queue.qsize()

    def empty(self) -> bool:
        return self._queue.empty()
