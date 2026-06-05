"""rigpa.core.resilience.timeout — asyncio.wait_for wrapper."""
from __future__ import annotations

import asyncio
from typing import Any, Callable, Awaitable


class Timeout:
    def __init__(self, seconds: float = 30.0) -> None:
        self.seconds = seconds

    async def call(self, fn: Callable[..., Awaitable[Any]], *args: Any, **kwargs: Any) -> Any:
        return await asyncio.wait_for(fn(*args, **kwargs), timeout=self.seconds)
