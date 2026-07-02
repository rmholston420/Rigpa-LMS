"""Event subscribers owned by the Magi plugin.

Slice 5.6 introduces the ``meditation.state.changed`` subscriber, which
stores the latest :class:`~rigpa.protocols.meditation.MeditationState` on
the ``MagiPlugin`` instance for future council context (gating and prompt
injection land in later slices).

Slice 5.7 adds the Gnosis research subscribers, which cache recent research
threads (``gnosis.research.started`` + ``gnosis.research.stage_complete``) so
the council can attach the most relevant reports to an incoming request.

Slice 5.8 adds the ``constitution.amended`` subscriber, which atomically
reloads the plugin's cached :class:`~rigpa_magi.policy.PolicySnapshot` when the
constitution version changes.
"""

from __future__ import annotations

from rigpa_magi.subscribers.constitution import (
    CONSTITUTION_AMENDED_TOPIC,
    handle_constitution_amended,
    subscribe_constitution,
    unsubscribe_constitution,
)
from rigpa_magi.subscribers.gnosis import (
    RESEARCH_STAGE_COMPLETE_TOPIC,
    RESEARCH_STARTED_TOPIC,
    handle_research_stage_complete,
    handle_research_started,
    subscribe_gnosis_evidence,
    unsubscribe_gnosis_evidence,
)
from rigpa_magi.subscribers.meditation import (
    MEDITATION_STATE_CHANGED_TOPIC,
    handle_meditation_state_changed,
    subscribe_meditation_state_changed,
)

__all__ = [
    "CONSTITUTION_AMENDED_TOPIC",
    "MEDITATION_STATE_CHANGED_TOPIC",
    "RESEARCH_STAGE_COMPLETE_TOPIC",
    "RESEARCH_STARTED_TOPIC",
    "handle_constitution_amended",
    "handle_meditation_state_changed",
    "handle_research_stage_complete",
    "handle_research_started",
    "subscribe_constitution",
    "subscribe_gnosis_evidence",
    "subscribe_meditation_state_changed",
    "unsubscribe_constitution",
    "unsubscribe_gnosis_evidence",
]
