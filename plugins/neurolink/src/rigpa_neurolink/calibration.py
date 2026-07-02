"""Per-session EEG calibration — §5.7.

Captures 60 seconds of baseline EEG (eyes open, relaxed), computes the
per-subject mean alpha-band power, and stores it in the :class:`EEGHub`
for downstream normalisation.

Without calibration, focus scores are relative to an arbitrary reference
power level.  With calibration each session is anchored to the subject's
individual resting alpha, making the scores robust to electrode impedance
variations and inter-subject differences in absolute EEG amplitude.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from rigpa_neurolink.hardware.base import EEGSample
    from rigpa_neurolink.hub import EEGHub

log = logging.getLogger(__name__)

_CALIBRATION_DURATION_S: float = 60.0
_ALPHA_BAND: tuple[float, float] = (8.0, 12.0)
_FS: float = 256.0  # sampling rate expected from hardware


class CalibrationSession:
    """Capture and analyse a resting-state baseline for one subject.

    Usage::

        session = CalibrationSession(hub)
        baseline = await session.run(adapter)
        # hub.get_baseline_alpha() now returns a positive float

    Parameters
    ----------
    hub:
        The :class:`EEGHub` to store the computed baseline in.
    duration_s:
        How many seconds of resting-state EEG to capture.  Defaults to 60.
    """

    def __init__(
        self,
        hub: EEGHub,
        *,
        duration_s: float = _CALIBRATION_DURATION_S,
    ) -> None:
        self._hub = hub
        self._duration_s = duration_s
        self._baseline_alpha: float | None = None
        self._started_at: float | None = None
        self._finished_at: float | None = None
        self._n_samples: int = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def run(self, adapter) -> float:  # adapter: HardwareAdapter
        """Collect baseline EEG and compute per-subject alpha power.

        Parameters
        ----------
        adapter:
            A connected :class:`~rigpa_neurolink.hardware.base.HardwareAdapter`.

        Returns
        -------
        float
            Mean alpha-band power (μV²/Hz) measured over the baseline period.

        Raises
        ------
        RuntimeError
            If fewer than 10 samples were captured during the baseline window.
        """
        # Lazy import to avoid circular deps
        from rigpa_neurolink.hardware.muse_s.compute import compute_band_power

        log.info(
            "CalibrationSession starting: %.0f s baseline (eyes open, relaxed).",
            self._duration_s,
        )
        self._started_at = time.monotonic()
        samples: list[EEGSample] = []

        deadline = self._started_at + self._duration_s
        while time.monotonic() < deadline:
            try:
                sample = await adapter.read_sample()
                samples.append(sample)
                self._n_samples += 1
            except Exception as exc:  # noqa: BLE001
                log.warning("CalibrationSession sample error: %s", exc)
            await asyncio.sleep(0.25)  # match EEGPump 4 Hz rate

        self._finished_at = time.monotonic()

        if len(samples) < 10:
            raise RuntimeError(
                f"Calibration failed: only {len(samples)} samples captured "
                f"(need at least 10 over {self._duration_s}s)."
            )

        # Use the first available channel for baseline estimation.
        first_channel = sorted(samples[0].channels.keys())[0]
        raw_values = [s.channels[first_channel] for s in samples]

        baseline = compute_band_power(raw_values, fs=_FS, band=_ALPHA_BAND)
        self._baseline_alpha = baseline
        self._hub.set_baseline_alpha(baseline)

        log.info(
            "CalibrationSession complete: %.0f samples, baseline_alpha=%.4f μV²/Hz.",
            len(samples),
            baseline,
        )
        return baseline

    # ------------------------------------------------------------------
    # Read-only properties
    # ------------------------------------------------------------------

    @property
    def baseline_alpha(self) -> float | None:
        """The computed baseline alpha power, or ``None`` before ``run()``."""
        return self._baseline_alpha

    @property
    def n_samples(self) -> int:
        """Number of EEG samples captured during the calibration window."""
        return self._n_samples

    @property
    def duration_actual_s(self) -> float | None:
        """Actual elapsed time of the calibration run in seconds."""
        if self._started_at is None or self._finished_at is None:
            return None
        return self._finished_at - self._started_at
