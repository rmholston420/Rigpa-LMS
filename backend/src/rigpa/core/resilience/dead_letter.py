"""rigpa.core.resilience.dead_letter — Record failed calls in a Redis DLQ."""
from __future__ import annotations

import json
import time
import traceback
from typing import Any, Callable, Awaitable


class DeadLetterQueue:
    def __init__(self, queue_name: str = "rigpa:dlq", max_entries: int = 1000) -> None:
        self.queue_name = queue_name
        self.max_entries = max_entries

    async def call(self, fn: Callable[..., Awaitable[Any]], *args: Any, **kwargs: Any) -> Any:
        try:
            return await fn(*args, **kwargs)
        except Exception as exc:
            await self._record(fn, exc)
            raise

    async def _record(self, fn: Callable, exc: Exception) -> None:
        try:
            from rigpa.core.redis import get_redis  # noqa: PLC0415
            redis = get_redis()
            entry = json.dumps(
                {
                    "ts": time.time(),
                    "fn": getattr(fn, "__qualname__", repr(fn)),
                    "error": repr(exc),
                    "traceback": traceback.format_exc(),
                },
                default=str,
            )
            await redis.lpush(self.queue_name, entry)
            await redis.ltrim(self.queue_name, 0, self.max_entries - 1)
        except Exception:
            pass
