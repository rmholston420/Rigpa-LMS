"""Tests for ``rigpa.protocols.twin_state.TwinStateSnapshot`` (Group G \u2014 Slice 1.G2)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from rigpa.protocols.twin_state import TwinStateSnapshot

pytestmark = pytest.mark.phase1


def test_empty_snapshot_constructs() -> None:
    snap = TwinStateSnapshot()
    for axis in (
        "biological",
        "cognitive",
        "contemplative",
        "epistemic",
        "intentional",
        "resources",
        "developmental",
    ):
        assert getattr(snap, axis) == {}


def test_populated_axes_round_trip_through_json() -> None:
    snap = TwinStateSnapshot(
        biological={"hrv_rmssd": 42.0},
        contemplative={"state": "SHAMATHA"},
        resources={"time": {"balance": 120, "unit": "minutes"}},
    )
    raw = snap.model_dump_json()
    restored = TwinStateSnapshot.model_validate_json(raw)
    assert restored.biological["hrv_rmssd"] == 42.0
    assert restored.contemplative["state"] == "SHAMATHA"
    assert restored.resources["time"]["balance"] == 120


def test_unknown_axis_rejected() -> None:
    with pytest.raises(ValidationError):
        TwinStateSnapshot(rogue_axis={"x": 1})  # type: ignore[call-arg]


def test_default_factory_isolates_instances() -> None:
    # Each construction must get its own dict, not a shared default
    a = TwinStateSnapshot()
    b = TwinStateSnapshot()
    a.biological["x"] = 1
    assert "x" not in b.biological


def test_seven_axes_exposed() -> None:
    snap = TwinStateSnapshot()
    fields = set(snap.model_dump().keys())
    expected = {
        "biological",
        "cognitive",
        "contemplative",
        "epistemic",
        "intentional",
        "resources",
        "developmental",
    }
    assert fields == expected
