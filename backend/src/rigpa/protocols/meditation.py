"""rigpa.protocols.meditation — MeditationState enum (Group F — Slice 1.F2).

Per ADR-029 the :class:`MeditationState` is a first-class kernel state, not a
plugin concern. Schedulers and plugins consult it (e.g. Forge pauses
non-``meditation_safe`` tasks while in :data:`MeditationState.SHAMATHA`).

Transitions between states are observed via the
``meditation.state.changed`` event whose payload schema is registered in
:mod:`rigpa.protocols.events.meditation.v1`.

Phase 1 ships only the enum — no hardware is wired (Phase 3 will). The values
match :class:`rigpa.protocols.events.meditation.v1.MeditationStateChangedPayload`
field constraints so producers cannot publish an unknown state.
"""

from __future__ import annotations

from enum import Enum

__all__ = ["MeditationState"]


class MeditationState(str, Enum):
    """First-class kernel meditation state (ADR-029).

    Values:

    * ``ACTIVE`` — no meditation in progress; ordinary scheduling.
    * ``ENTERING`` — practitioner is preparing; non-critical writes pause.
    * ``SHAMATHA`` — calm-abiding; only ``meditation_safe`` tasks run.
    * ``VIPASHYANA`` — insight; same gating as ``SHAMATHA`` plus reflective
      logging is suppressed.
    * ``RIGPA`` — pure-awareness state; kernel runs in absolute minimum mode.
    * ``INTEGRATION`` — post-session integration; normal scheduling resumes
      gradually.
    """

    ACTIVE = "ACTIVE"
    ENTERING = "ENTERING"
    SHAMATHA = "SHAMATHA"
    VIPASHYANA = "VIPASHYANA"
    RIGPA = "RIGPA"
    INTEGRATION = "INTEGRATION"
