"""Dead Letter Queue — stores failed messages for later inspection/replay.

Migrated from v2 tektos/dead_letter_service.py.
In-memory implementation; can be replaced with a persistent backend.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine, Generic, List, Optional, TypeVar

T = TypeVar("T")


@dataclass
class DeadLetter(Generic[T]):
    """A single failed message."""

    payload: T
    error: str
    attempts: int
    enqueued_at: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)


class DeadLetterQueue(Generic[T]):
    """Collects failed messages with optional replay capability.

    Args:
        name: Queue identifier for logging.
        max_size: Maximum retained dead letters (oldest discarded on overflow).
    """

    def __init__(self, name: str = "dlq", max_size: int = 1000) -> None:
        self.name = name
        self.max_size = max_size
        self._letters: List[DeadLetter[T]] = []
        self._lock = asyncio.Lock()

    async def enqueue(
        self,
        payload: T,
        error: Exception,
        attempts: int = 1,
        metadata: Optional[dict[str, Any]] = None,
    ) -> DeadLetter[T]:
        """Add a failed message to the DLQ."""
        letter: DeadLetter[T] = DeadLetter(
            payload=payload,
            error=str(error),
            attempts=attempts,
            metadata=metadata or {},
        )
        async with self._lock:
            if len(self._letters) >= self.max_size:
                self._letters.pop(0)
            self._letters.append(letter)
        return letter

    async def drain(self) -> List[DeadLetter[T]]:
        """Remove and return all dead letters."""
        async with self._lock:
            letters, self._letters = self._letters[:], []
        return letters

    async def replay(
        self,
        handler: Callable[[T], Coroutine[Any, Any, Any]],
        *,
        remove_on_success: bool = True,
    ) -> dict[str, int]:
        """Replay all dead letters through *handler*.

        Returns a summary ``{"replayed": N, "failed": M}``.
        """
        letters = await self.drain()
        replayed = failed = 0
        for letter in letters:
            try:
                await handler(letter.payload)
                replayed += 1
            except Exception:
                if not remove_on_success:
                    await self.enqueue(
                        letter.payload,
                        Exception("replay failed"),
                        attempts=letter.attempts + 1,
                        metadata=letter.metadata,
                    )
                failed += 1
        return {"replayed": replayed, "failed": failed}

    @property
    def size(self) -> int:
        return len(self._letters)

    def __repr__(self) -> str:
        return f"DeadLetterQueue(name={self.name!r}, size={self.size})"
