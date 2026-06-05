"""
rigpa.core.events.bus
──────────────────────
Async in-process event bus with background-publish support.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any, Callable, Awaitable

from rigpa.core.logging import get_logger

log = get_logger(__name__)

EventHandler = Callable[[str, Any], Awaitable[None]]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: EventHandler) -> None:
        self._handlers[event_type].append(handler)

    def unsubscribe(self, event_type: str, handler: EventHandler) -> None:
        if event_type in self._handlers:
            try:
                self._handlers[event_type].remove(handler)
            except ValueError:
                pass

    async def publish(self, event_type: str, payload: Any = None) -> None:
        """Run all handlers sequentially. Errors are logged, not raised."""
        for handler in list(self._handlers.get(event_type, [])):
            try:
                await handler(event_type, payload)
            except Exception as exc:
                log.error(
                    "event_handler_error",
                    event_type=event_type,
                    handler=getattr(handler, "__qualname__", repr(handler)),
                    error=str(exc),
                )

    async def publish_background(self, event_type: str, payload: Any = None) -> None:
        """Fire-and-forget: schedule handlers as a background asyncio task."""
        asyncio.create_task(self.publish(event_type, payload), name=f"event:{event_type}")

    def clear(self) -> None:
        self._handlers.clear()


_bus: EventBus | None = None


def get_event_bus() -> EventBus:
    global _bus  # noqa: PLW0603
    if _bus is None:
        _bus = EventBus()
    return _bus
