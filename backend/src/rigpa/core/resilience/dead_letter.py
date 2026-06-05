"""
rigpa.core.resilience.dead_letter — Redis-backed dead-letter queue.

When a call fails after all retries are exhausted, the DeadLetterQueue
writes a JSON record to a Redis list so the failure can be inspected,
replayed, or alerted on later.
"""

from __future__ import annotations

import json
import time
from typing import Any, Awaitable, Callable

import structlog

from rigpa.core.redis import get_redis

log = structlog.get_logger(__name__)


class DeadLetterQueue:
    """
    Write failed call metadata to a Redis list.

    Args:
        queue_name: Redis key for the list (e.g. ``"dlq:payments"``).
        max_length: Maximum number of entries kept in the list (FIFO trim).
    """

    def __init__(self, queue_name: str = "dlq:default", max_length: int = 1000) -> None:
        self.queue_name = queue_name
        self.max_length = max_length

    async def write(
        self,
        fn_name: str,
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
        exc: Exception,
    ) -> None:
        """Write a dead-letter entry to Redis."""
        entry = {
            "ts": time.time(),
            "fn": fn_name,
            "args": repr(args),
            "kwargs": repr(kwargs),
            "error": str(exc),
            "error_type": type(exc).__name__,
        }
        try:
            r = get_redis()
            await r.rpush(self.queue_name, json.dumps(entry))
            await r.ltrim(self.queue_name, -self.max_length, -1)
            log.warning(
                "dead_letter_written",
                queue=self.queue_name,
                fn=fn_name,
                error=str(exc),
            )
        except Exception as redis_exc:
            log.error(
                "dead_letter_write_failed",
                queue=self.queue_name,
                error=str(redis_exc),
            )

    async def call(
        self,
        fn: Callable[..., Awaitable[Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """
        Execute ``fn``; on failure write to DLQ and re-raise.
        """
        try:
            return await fn(*args, **kwargs)
        except Exception as exc:
            await self.write(fn.__name__, args, kwargs, exc)
            raise
