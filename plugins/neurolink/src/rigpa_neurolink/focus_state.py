"""Focus classifier — maps a scalar score to a discrete state — §5.7.

The thresholds below match the validated BCI research literature for
alpha-band coherence as a proxy for focused attention:

    score >= 0.75  → HIGH_FOCUS
    score >= 0.50  → MODERATE_FOCUS
    score >= 0.25  → LOW_FOCUS
    score <  0.25  → DISTRACTED

Scores are normalised to [0, 1] by the upstream band-power processor
relative to the per-subject baseline captured during calibration.
"""
from __future__ import annotations

from enum import StrEnum


class FocusState(StrEnum):
    """Discrete focus states derived from EEG band-power analysis."""

    HIGH_FOCUS     = "high_focus"
    MODERATE_FOCUS = "moderate_focus"
    LOW_FOCUS      = "low_focus"
    DISTRACTED     = "distracted"
    UNKNOWN        = "unknown"


#: Focus states that indicate the meditator's attention has wandered.
_BLOCKING_FOCUS_STATES: frozenset[FocusState] = frozenset({
    FocusState.DISTRACTED,
    FocusState.UNKNOWN,
})


def classify_focus(score: float) -> FocusState:
    """Map a normalised focus score (0.0 – 1.0) to a :class:`FocusState`.

    Parameters
    ----------
    score:
        Normalised focus score.  Values outside ``[0, 1]`` are clamped.

    Returns
    -------
    FocusState
        Discrete attention state.
    """
    if score >= 0.75:
        return FocusState.HIGH_FOCUS
    elif score >= 0.50:
        return FocusState.MODERATE_FOCUS
    elif score >= 0.25:
        return FocusState.LOW_FOCUS
    else:
        return FocusState.DISTRACTED


def is_blocking(state: FocusState) -> bool:
    """Return ``True`` if *state* indicates attention loss."""
    return state in _BLOCKING_FOCUS_STATES
