"""Tests for ``rigpa.protocols.meditation.MeditationState`` (Group F — Slice 1.F2)."""

from __future__ import annotations

import pytest

from rigpa.protocols.events.meditation.v1 import MeditationStateChangedPayload
from rigpa.protocols.meditation import MeditationState

pytestmark = pytest.mark.phase1


def test_meditation_state_has_expected_members() -> None:
    expected = {
        "ACTIVE",
        "ENTERING",
        "SHAMATHA",
        "VIPASHYANA",
        "RIGPA",
        "INTEGRATION",
    }
    assert {m.value for m in MeditationState} == expected


def test_meditation_state_is_str_enum() -> None:
    assert isinstance(MeditationState.SHAMATHA, str)
    assert MeditationState.SHAMATHA == "SHAMATHA"


def test_meditation_state_values_round_trip_through_event_payload() -> None:
    # The event payload's ``new_state`` / ``previous_state`` fields are typed as
    # plain str so producers can feed MeditationState values straight in.
    payload = MeditationStateChangedPayload(
        previous_state=MeditationState.ACTIVE.value,
        new_state=MeditationState.SHAMATHA.value,
        session_id="s-1",
        duration_seconds=0.0,
        changed_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
    )
    assert payload.previous_state == "ACTIVE"
    assert payload.new_state == "SHAMATHA"


def test_meditation_state_membership_check() -> None:
    assert MeditationState("RIGPA") is MeditationState.RIGPA
    with pytest.raises(ValueError):
        MeditationState("not_a_state")
