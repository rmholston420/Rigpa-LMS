"""Event subscribers owned by the Magi plugin.

Slice 5.6 introduces the ``meditation.state.changed`` subscriber, which
stores the latest :class:`~rigpa.protocols.meditation.MeditationState` on
the ``MagiPlugin`` instance for future council context (gating and prompt
injection land in later slices).
"""

from __future__ import annotations

from rigpa_magi.subscribers.meditation import (
    MEDITATION_STATE_CHANGED_TOPIC,
    handle_meditation_state_changed,
    subscribe_meditation_state_changed,
)

__all__ = [
    "MEDITATION_STATE_CHANGED_TOPIC",
    "handle_meditation_state_changed",
    "subscribe_meditation_state_changed",
]
