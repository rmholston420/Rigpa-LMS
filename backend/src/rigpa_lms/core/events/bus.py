"""
rigpa_lms.core.events.bus — Lightweight async in-process event bus.

Handlers are coroutines. Exceptions in handlers are logged and swallowed
so that one broken handler cannot crash the publisher.

Note: structlog treats ``event`` as its first positional argument (the
message string). Never pass ``event=`` as a keyword argument to any
structlog logger call — use ``evt=`` or another name instead.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Awaitable, Callable

import structlog

log = structlog.get_logger(__name__)

EventHandler = Callable[[str, Any], Awaitable[None]]


class EventBus:
    """Simple async pub/sub event bus."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: EventHandler) -> None:
        """
        Register ``handler`` for ``event_type``.

        The same handler can be registered multiple times (idempotency
        is the caller's responsibility).
        """
        self._handlers[event_type].append(handler)
        log.debug("event_subscribed", evt=event_type, handler=handler.__qualname__)

    def unsubscribe(self, event_type: str, handler: EventHandler) -> None:
        """
        Remove ``handler`` from ``event_type`` subscriptions.

        Silently ignores unknown event types or handlers.
        """
        if event_type in self._handlers:
            try:
                self._handlers[event_type].remove(handler)
            except ValueError:
                pass

    async def publish(self, event_type: str, payload: Any = None) -> None:
        """
        Deliver ``payload`` to all handlers subscribed to ``event_type``.

        Exceptions in individual handlers are caught, logged, and not
        re-raised so that a single broken handler cannot abort delivery
        to subsequent handlers.

        Args:
            event_type: String event identifier (use constants from
                        ``rigpa_lms.core.events.types``).
            payload:    Arbitrary data passed to handlers.
        """
        handlers = list(self._handlers.get(event_type, []))
        log.debug("event_publishing", evt=event_type, handler_count=len(handlers))
        for handler in handlers:
            try:
                await handler(event_type, payload)
            except Exception as exc:
                log.error(
                    "event_handler_error",
                    evt=event_type,
                    handler=getattr(handler, "__qualname__", repr(handler)),
                    error=str(exc),
                )

    def clear(self) -> None:
        """Remove all subscriptions (useful in tests)."""
        self._handlers.clear()


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_bus: EventBus | None = None


def get_event_bus() -> EventBus:
    """Return the shared EventBus, creating it on first call."""
    global _bus
    if _bus is None:
        _bus = EventBus()
    return _bus
