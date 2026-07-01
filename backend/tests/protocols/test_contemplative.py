"""Tests for ``rigpa.protocols.contemplative.ContemplativeState`` (Group G \u2014 Slice 1.G1)."""

from __future__ import annotations

import pytest

from rigpa.protocols.contemplative import ContemplativeState
from rigpa.protocols.meditation import MeditationState

pytestmark = pytest.mark.phase1


class _FullState:
    def __init__(
        self,
        current: MeditationState,
        duration_seconds: float = 0.0,
        session_id: str | None = None,
    ) -> None:
        self.current = current
        self.duration_seconds = duration_seconds
        self.session_id = session_id

    def is_deep(self) -> bool:
        return self.current in (
            MeditationState.SHAMATHA,
            MeditationState.VIPASHYANA,
            MeditationState.RIGPA,
        )

    def is_protected(self) -> bool:
        return self.current is not MeditationState.ACTIVE


class _PartialState:
    def __init__(self) -> None:
        self.current = MeditationState.ACTIVE
        self.duration_seconds = 0.0
        self.session_id: str | None = None

    # missing is_deep / is_protected


def test_contemplative_state_accepts_full_duck_type() -> None:
    state = _FullState(MeditationState.SHAMATHA, 60.0, "session-1")
    assert isinstance(state, ContemplativeState)


def test_contemplative_state_rejects_partial_implementation() -> None:
    assert not isinstance(_PartialState(), ContemplativeState)


def test_is_deep_true_for_three_deep_states() -> None:
    for st in (
        MeditationState.SHAMATHA,
        MeditationState.VIPASHYANA,
        MeditationState.RIGPA,
    ):
        assert _FullState(st).is_deep() is True


def test_is_deep_false_for_active_entering_integration() -> None:
    for st in (
        MeditationState.ACTIVE,
        MeditationState.ENTERING,
        MeditationState.INTEGRATION,
    ):
        assert _FullState(st).is_deep() is False


def test_is_protected_false_only_for_active() -> None:
    assert _FullState(MeditationState.ACTIVE).is_protected() is False
    for st in (
        MeditationState.ENTERING,
        MeditationState.SHAMATHA,
        MeditationState.VIPASHYANA,
        MeditationState.RIGPA,
        MeditationState.INTEGRATION,
    ):
        assert _FullState(st).is_protected() is True


def test_session_id_optional() -> None:
    s = _FullState(MeditationState.RIGPA, 3.0, None)
    assert s.session_id is None
    assert isinstance(s, ContemplativeState)
