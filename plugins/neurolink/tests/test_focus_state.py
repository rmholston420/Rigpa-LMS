"""Unit tests for focus state classification (spec §7.10).

Tests boundary values, enum membership, and that DISTRACTED is in
_BLOCKING_FOCUS_STATES so the goal executor can gate on it.
"""
from __future__ import annotations

import pytest

from rigpa_neurolink.focus_state import (
    FocusState,
    classify_focus,
    _BLOCKING_FOCUS_STATES,
)


# ---------------------------------------------------------------------------
# classify_focus boundary values
# ---------------------------------------------------------------------------

def test_score_above_075_is_high_focus():
    assert classify_focus(0.75) == FocusState.HIGH_FOCUS
    assert classify_focus(1.00) == FocusState.HIGH_FOCUS
    assert classify_focus(0.76) == FocusState.HIGH_FOCUS


def test_score_050_to_074_is_moderate_focus():
    assert classify_focus(0.50) == FocusState.MODERATE_FOCUS
    assert classify_focus(0.74) == FocusState.MODERATE_FOCUS
    assert classify_focus(0.62) == FocusState.MODERATE_FOCUS


def test_score_025_to_049_is_low_focus():
    assert classify_focus(0.25) == FocusState.LOW_FOCUS
    assert classify_focus(0.49) == FocusState.LOW_FOCUS
    assert classify_focus(0.30) == FocusState.LOW_FOCUS


def test_score_below_025_is_distracted():
    assert classify_focus(0.24) == FocusState.DISTRACTED
    assert classify_focus(0.00) == FocusState.DISTRACTED
    assert classify_focus(-0.5) == FocusState.DISTRACTED


# ---------------------------------------------------------------------------
# Exact boundary values (lower inclusive)
# ---------------------------------------------------------------------------

def test_exact_boundary_075():
    """Score of exactly 0.75 must be HIGH_FOCUS."""
    assert classify_focus(0.75) == FocusState.HIGH_FOCUS


def test_exact_boundary_050():
    """Score of exactly 0.50 must be MODERATE_FOCUS."""
    assert classify_focus(0.50) == FocusState.MODERATE_FOCUS


def test_exact_boundary_025():
    """Score of exactly 0.25 must be LOW_FOCUS."""
    assert classify_focus(0.25) == FocusState.LOW_FOCUS


# ---------------------------------------------------------------------------
# _BLOCKING_FOCUS_STATES
# ---------------------------------------------------------------------------

def test_distracted_is_in_blocking_states():
    """DISTRACTED must be in _BLOCKING_FOCUS_STATES (gates goal execution)."""
    assert FocusState.DISTRACTED in _BLOCKING_FOCUS_STATES


def test_unknown_is_in_blocking_states():
    """UNKNOWN must also be in _BLOCKING_FOCUS_STATES."""
    assert FocusState.UNKNOWN in _BLOCKING_FOCUS_STATES


def test_high_focus_not_blocking():
    """HIGH_FOCUS must NOT be a blocking state."""
    assert FocusState.HIGH_FOCUS not in _BLOCKING_FOCUS_STATES


def test_moderate_focus_not_blocking():
    """MODERATE_FOCUS must NOT be a blocking state."""
    assert FocusState.MODERATE_FOCUS not in _BLOCKING_FOCUS_STATES


def test_low_focus_not_blocking():
    """LOW_FOCUS must NOT be a blocking state."""
    assert FocusState.LOW_FOCUS not in _BLOCKING_FOCUS_STATES


# ---------------------------------------------------------------------------
# FocusState enum completeness
# ---------------------------------------------------------------------------

def test_all_states_are_defined():
    """All five expected FocusState members must be present."""
    expected = {"HIGH_FOCUS", "MODERATE_FOCUS", "LOW_FOCUS", "DISTRACTED", "UNKNOWN"}
    actual = {s.name for s in FocusState}
    assert expected <= actual
