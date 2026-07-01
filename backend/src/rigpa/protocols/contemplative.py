"""rigpa.protocols.contemplative — ContemplativeState Protocol (ADR-041).

Defines the structural-typing contract that Phase-3 neurolink components and
the JourneyEngine will consume. Phase 1 only ships the Protocol surface; real
hardware bindings land in Phase 3.

The Protocol distinguishes two derived predicates:

* :meth:`ContemplativeState.is_deep` — ``True`` while in any of the deep
  meditation states (SHAMATHA, VIPASHYANA, RIGPA). Schedulers may use this to
  raise their evidence threshold before mutating user-visible state.
* :meth:`ContemplativeState.is_protected` — ``True`` while scheduled tasks
  SHOULD be paused. Implementations decide which states qualify; typical
  policy treats all non-ACTIVE states as protected.

See :mod:`rigpa.protocols.meditation` for the enum of states themselves.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from rigpa.protocols.meditation import MeditationState

__all__ = ["ContemplativeState"]


@runtime_checkable
class ContemplativeState(Protocol):
    """State protocol consumed by neurolink JourneyEngine (ADR-041).

    Implementations are NOT required to inherit from this Protocol; any object
    with the matching attributes and methods satisfies ``isinstance()``.
    """

    current: MeditationState
    duration_seconds: float
    session_id: str | None

    def is_deep(self) -> bool:
        """``True`` for ``SHAMATHA``, ``VIPASHYANA``, ``RIGPA``."""
        ...

    def is_protected(self) -> bool:
        """``True`` when scheduled tasks SHOULD pause."""
        ...
