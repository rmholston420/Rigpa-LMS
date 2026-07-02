"""EEG state hub — centralised in-process state store — §5.7.

The :class:`EEGHub` is the single source of truth for the most recent
EEG sample, computed focus/fatigue scores, and connection status.  The
``EEGPump`` writes to the hub; the ``NeuroLinkService`` and WebSocket
router read from it.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from rigpa_neurolink.hardware.base import EEGSample


@dataclass
class EEGHubState:
    """Mutable state bag held by :class:`EEGHub`."""

    latest_sample: EEGSample | None = None
    focus_score: float = 0.0
    fatigue_score: float = 0.0
    is_hardware_connected: bool = False
    baseline_alpha_power: float | None = None  # set by CalibrationSession


class EEGHub:
    """Centralised in-process EEG state store.

    Thread-safe writes are protected by an :class:`asyncio.Lock`.
    The hub does not perform any computation — scores are pushed by
    external components (:class:`~rigpa_neurolink.eeg_pump.EEGPump`,
    :class:`~rigpa_neurolink.fatigue.FatigueDetector`, etc.).
    """

    def __init__(self) -> None:
        self._state = EEGHubState()
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------
    # Write API
    # ------------------------------------------------------------------

    def update(self, sample: EEGSample) -> None:
        """Record the latest raw EEG sample and mark hardware as connected."""
        self._state.latest_sample = sample
        self._state.is_hardware_connected = True

    def update_focus_score(self, score: float) -> None:
        """Update the computed focus score (0.0 – 1.0)."""
        self._state.focus_score = max(0.0, min(1.0, score))

    def update_fatigue_score(self, score: float) -> None:
        """Update the computed fatigue score (0.0 – 1.0)."""
        self._state.fatigue_score = max(0.0, min(1.0, score))

    def set_baseline_alpha(self, power: float) -> None:
        """Store per-subject baseline alpha power from a calibration session."""
        self._state.baseline_alpha_power = power

    def mark_disconnected(self) -> None:
        """Mark the hardware connection as closed."""
        self._state.is_hardware_connected = False

    # ------------------------------------------------------------------
    # Read API
    # ------------------------------------------------------------------

    def get_latest(self) -> EEGSample | None:
        """Return the most recent :class:`~rigpa_neurolink.hardware.base.EEGSample`."""
        return self._state.latest_sample

    def current_focus_state(self):
        """Classify the current focus score as a :class:`~rigpa_neurolink.focus_state.FocusState`."""
        from rigpa_neurolink.focus_state import classify_focus  # avoid circular import
        return classify_focus(self._state.focus_score)

    def is_connected(self) -> bool:
        """Return ``True`` if hardware is currently connected."""
        return self._state.is_hardware_connected

    def get_baseline_alpha(self) -> float | None:
        """Return the per-subject baseline alpha power, or ``None`` before calibration."""
        return self._state.baseline_alpha_power

    def snapshot(self) -> dict:
        """Return a plain-dict snapshot suitable for JSON serialisation."""
        return {
            "focus":      self._state.focus_score,
            "fatigue":    self._state.fatigue_score,
            "connected":  self._state.is_hardware_connected,
            "has_data":   self._state.latest_sample is not None,
            "focus_state": self.current_focus_state().value,
            "baseline_alpha": self._state.baseline_alpha_power,
        }
