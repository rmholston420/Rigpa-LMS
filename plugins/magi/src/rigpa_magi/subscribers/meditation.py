"""Subscriber for the ``meditation.state.changed`` topic (Slice 5.6).

Establishes the event edge that lets the Magi council become aware of the
practitioner's current :class:`~rigpa.protocols.meditation.MeditationState`.
Per ADR-029 the meditation state is a first-class kernel state; producers
(the neurolink BLE adapter, Phase 3) publish transitions on the shared
in-process :class:`~rigpa.core.events.EventBus`.

Slice 5.6 responsibilities (subscriber-only):

* Register a handler on the shared in-process EventBus so
  ``meditation.state.changed`` envelopes are delivered to Magi.
* Coerce the payload's ``new_state`` string into a
  :class:`MeditationState` and hand it to a caller-supplied setter so
  the latest state can live on the ``MagiPlugin`` instance for future
  council context.

Slice 5.6 does **not** gate council resolution or inject the state into
prompts — those land in later slices. There is NO producer/neurolink
change in this slice.

The handler is defensive: it accepts either a mapping (JSON payload from
the bus after ``model_dump``) or a bare attribute-object, and on an
unknown/empty ``new_state`` it logs a warning and returns early rather
than raising (the legacy bus swallows handler exceptions, but a clean
early-return keeps the signal visible in tests).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import structlog
from rigpa.core.events import get_event_bus
from rigpa.protocols.meditation import MeditationState

if TYPE_CHECKING:
    from collections.abc import Callable

log = structlog.get_logger(__name__)
_stdlog = logging.getLogger(__name__)

__all__ = [
    "MEDITATION_STATE_CHANGED_TOPIC",
    "handle_meditation_state_changed",
    "subscribe_meditation_state_changed",
]


#: Local mirror of the kernel constant. Duplicated intentionally per
#: ADR-007 (no cross-plugin imports of the neurolink/kernel event
#: string); if the topic string drifts, the two constants disagree and
#: the test-suite catches it.
MEDITATION_STATE_CHANGED_TOPIC: str = "meditation.state.changed"


async def handle_meditation_state_changed(
    event_type: str,
    payload: Any,
    on_state: Callable[[MeditationState], None],
) -> None:
    """Handle one ``meditation.state.changed`` envelope.

    Matches the kernel ``EventHandler`` signature
    ``(event_type, payload) -> Awaitable[None]`` once ``on_state`` is
    bound via :func:`subscribe_meditation_state_changed`. Defensively
    extracts ``new_state`` from a mapping OR an attribute-object, coerces
    it to :class:`MeditationState`, and calls ``on_state`` on success. An
    unknown or empty value logs a warning and returns early (never
    raises).
    """
    del event_type  # already known via the subscription; kept for API parity
    if isinstance(payload, dict):
        new_state = payload.get("new_state")
    else:
        new_state = getattr(payload, "new_state", None)

    if not new_state:
        _stdlog.warning("magi_meditation_state_changed_missing_new_state: payload=%r", payload)
        return

    try:
        state = MeditationState(new_state)
    except ValueError:
        _stdlog.warning("magi_meditation_state_changed_unknown_state: new_state=%r", new_state)
        return

    on_state(state)
    log.info(
        "magi_meditation_state_changed_received",
        new_state=state.value,
    )


def subscribe_meditation_state_changed(
    on_state: Callable[[MeditationState], None],
) -> Callable[[str, Any], Any]:
    """Register a closure handler on the shared EventBus.

    Builds a handler that closes over ``on_state`` (so the plugin can
    store the latest state on its instance) and subscribes it to
    :data:`MEDITATION_STATE_CHANGED_TOPIC`. Returns the handler reference
    so the caller can later :func:`unsubscribe` the exact same object
    during shutdown. Called from :py:meth:`MagiPlugin.startup`.
    """

    async def _handler(event_type: str, payload: Any) -> None:
        await handle_meditation_state_changed(event_type, payload, on_state)

    get_event_bus().subscribe(MEDITATION_STATE_CHANGED_TOPIC, _handler)
    log.debug(
        "magi_subscribed_meditation_state_changed",
        topic=MEDITATION_STATE_CHANGED_TOPIC,
    )
    return _handler
