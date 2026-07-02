"""Muse S Gen 1 DSP — band-power computation — §5.5.

All computations use NumPy + SciPy (Welch's PSD method).  Raw ADC values
are scaled to microvolts using the Muse S Gen 1 12-bit ADC parameters
before any spectral analysis.

12-bit ADC normalisation:
    scale_factor = (1800.0 / (2**12 - 1)) / 1.5
    The Muse S uses a 1.8 V reference voltage, 12-bit resolution, and
    a front-end gain of 1.5 ×, yielding ≈70 μV/LSB.

Band definitions (Hz):
    delta  : 1 – 4
    theta  : 4 – 8
    alpha  : 8 – 12
    beta   : 12 – 30
    gamma  : 30 – 100
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from scipy.signal import welch

if TYPE_CHECKING:
    from collections.abc import Sequence

# ---------------------------------------------------------------------------
# ADC normalisation constants — Muse S Gen 1
# ---------------------------------------------------------------------------
_ADC_REF_VOLTS: float = 1800.0  # mV (1.8 V)
_ADC_BITS: int = 12
_ADC_GAIN: float = 1.5

# scale_factor: raw ADC units → microvolts
SCALE_FACTOR_UV: float = (_ADC_REF_VOLTS / (2**_ADC_BITS - 1)) / _ADC_GAIN

# ---------------------------------------------------------------------------
# EEG frequency bands
# ---------------------------------------------------------------------------
BANDS: dict[str, tuple[float, float]] = {
    "delta": (1.0, 4.0),
    "theta": (4.0, 8.0),
    "alpha": (8.0, 12.0),
    "beta":  (12.0, 30.0),
    "gamma": (30.0, 100.0),
}


def scale_to_uv(raw_samples: np.ndarray) -> np.ndarray:
    """Convert raw Gen 1 ADC values to microvolts.

    Parameters
    ----------
    raw_samples:
        1-D or 2-D NumPy array of raw ADC integer / float values.

    Returns
    -------
    numpy.ndarray
        Same shape, values in microvolts.
    """
    return raw_samples * SCALE_FACTOR_UV


def compute_band_power(
    eeg_samples: Sequence[float],
    fs: float = 256.0,
    band: tuple[float, float] = (8.0, 12.0),
) -> float:
    """Compute mean band power for a single EEG channel using Welch's method.

    Parameters
    ----------
    eeg_samples:
        Sequence of raw ADC sample values for **one** channel.
    fs:
        Sampling frequency in Hz.  Defaults to 256 Hz (Muse S native rate).
    band:
        Frequency band ``(low_hz, high_hz)`` to integrate.  Defaults to
        the alpha band ``(8, 12)``.

    Returns
    -------
    float
        Mean power spectral density (μV²/Hz) integrated over *band*.
    """
    signal = scale_to_uv(np.asarray(eeg_samples, dtype=np.float64))

    # Welch's method — use a 256-sample (1 s) window if we have enough data,
    # otherwise fall back to the full signal length.
    nperseg = min(256, len(signal))
    freqs, psd = welch(signal, fs=fs, nperseg=nperseg)

    low, high = band
    band_mask = (freqs >= low) & (freqs <= high)
    if not np.any(band_mask):
        return 0.0

    return float(np.mean(psd[band_mask]))


def compute_all_bands(
    eeg_samples: Sequence[float],
    fs: float = 256.0,
) -> dict[str, float]:
    """Compute band power for all five standard EEG bands.

    Parameters
    ----------
    eeg_samples:
        Raw ADC samples for a single channel.
    fs:
        Sampling frequency in Hz.

    Returns
    -------
    dict[str, float]
        Keys: ``"delta"``, ``"theta"``, ``"alpha"``, ``"beta"``, ``"gamma"``.
        Values: mean PSD (μV²/Hz) for each band.
    """
    return {
        name: compute_band_power(eeg_samples, fs=fs, band=freq_range)
        for name, freq_range in BANDS.items()
    }
