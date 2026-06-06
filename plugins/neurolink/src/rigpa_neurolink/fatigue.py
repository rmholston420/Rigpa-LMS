"""Fatigue detector — rolling theta/alpha ratio — §5.7.

Elevated frontal theta power relative to alpha power is a well-validated
EEG marker of cognitive fatigue (Klimesch, 1999; Oken et al., 2006).

This module computes a rolling-window theta/alpha ratio and produces a
normalised fatigue score in [0, 1].  A 30-sample window at 4 Hz covers
≈7.5 seconds of EEG, which provides enough temporal context for a stable
estimate while remaining responsive to rapid changes in alertness state.
"""
from __future__ import annotations

import math
from collections import deque
from typing import Deque, Sequence

_WINDOW_SIZE: int = 30  # samples at 4 Hz ≈ 7.5 s

# Normalisation ceiling: a theta/alpha ratio above this maps to score=1.0
_RATIO_SATURATION: float = 3.0


class FatigueDetector:
    """Compute a rolling fatigue score from theta and alpha band power.

    Maintains a FIFO window of recent theta/alpha ratios.  On each call
    to :meth:`update` the detector returns an updated fatigue score.

    Parameters
    ----------
    window_size:
        Number of samples in the rolling window.  Defaults to 30.
    ratio_saturation:
        Theta/alpha ratio that maps to a fatigue score of 1.0.
        Defaults to 3.0.
    """

    def __init__(
        self,
        window_size: int = _WINDOW_SIZE,
        ratio_saturation: float = _RATIO_SATURATION,
    ) -> None:
        self._window: Deque[float] = deque(maxlen=window_size)
        self._ratio_saturation = ratio_saturation

    def update(self, theta_power: float, alpha_power: float) -> float:
        """Feed one band-power measurement and return the current fatigue score.

        Parameters
        ----------
        theta_power:
            Mean theta-band PSD (μV²/Hz) for this time step.
        alpha_power:
            Mean alpha-band PSD (μV²/Hz) for this time step.

        Returns
        -------
        float
            Normalised fatigue score in [0.0, 1.0].
            0.0 = fully alert, 1.0 = high fatigue.
        """
        # Guard against divide-by-zero and non-positive values.
        if alpha_power <= 0.0:
            ratio = self._ratio_saturation  # maximum fatigue if no alpha
        else:
            ratio = max(0.0, theta_power) / alpha_power

        self._window.append(ratio)
        return self._score()

    def current_score(self) -> float:
        """Return the latest fatigue score without updating the window."""
        return self._score()

    def reset(self) -> None:
        """Clear the rolling window (e.g. at session start)."""
        self._window.clear()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _score(self) -> float:
        """Compute a normalised [0, 1] score from the current window."""
        if not self._window:
            return 0.0
        mean_ratio = sum(self._window) / len(self._window)
        # Sigmoid-like clamp: ratio → linear in [0, saturation], then clip.
        return min(1.0, mean_ratio / self._ratio_saturation)
