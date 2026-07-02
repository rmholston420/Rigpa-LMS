"""Muse S Athena DSP — band-power computation — §5.6.

Identical algorithm to Gen 1 (Welch's PSD) but with 14-bit ADC normalisation:

    scale_factor = (4500.0 / (2**14 - 1)) / 1.5

    - Reference voltage : 4.5 V
    - ADC resolution    : 14 bits
    - Front-end gain    : 1.5 ×
    - Result            : ≈18.3 μV/LSB
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from scipy.signal import welch

if TYPE_CHECKING:
    from collections.abc import Sequence

# ---------------------------------------------------------------------------
# ADC normalisation constants — Muse S Athena (14-bit)
# ---------------------------------------------------------------------------
_ADC_REF_MV: float = 4500.0   # mV (4.5 V)
_ADC_BITS: int = 14
_ADC_GAIN: float = 1.5

# raw ADC units → microvolts
SCALE_FACTOR_UV: float = (_ADC_REF_MV / (2**_ADC_BITS - 1)) / _ADC_GAIN

# Re-use the same band definitions as Gen 1.
BANDS: dict[str, tuple[float, float]] = {
    "delta": (1.0,  4.0),
    "theta": (4.0,  8.0),
    "alpha": (8.0,  12.0),
    "beta":  (12.0, 30.0),
    "gamma": (30.0, 100.0),
}


def scale_to_uv(raw_samples: np.ndarray) -> np.ndarray:
    """Convert raw Athena ADC values to microvolts."""
    return raw_samples * SCALE_FACTOR_UV


def compute_band_power(
    eeg_samples: Sequence[float],
    fs: float = 256.0,
    band: tuple[float, float] = (8.0, 12.0),
) -> float:
    """Compute mean band power for one EEG channel using Welch's method.

    Parameters
    ----------
    eeg_samples:
        Raw ADC sample values for a single channel.
    fs:
        Sampling frequency in Hz (Muse S Athena native rate: 256 Hz).
    band:
        ``(low_hz, high_hz)`` frequency band.

    Returns
    -------
    float
        Mean PSD (μV²/Hz) integrated over *band*.
    """
    signal = scale_to_uv(np.asarray(eeg_samples, dtype=np.float64))
    nperseg = min(256, len(signal))
    freqs, psd = welch(signal, fs=fs, nperseg=nperseg)

    low, high = band
    mask = (freqs >= low) & (freqs <= high)
    if not np.any(mask):
        return 0.0
    return float(np.mean(psd[mask]))


def compute_all_bands(
    eeg_samples: Sequence[float],
    fs: float = 256.0,
) -> dict[str, float]:
    """Compute power in all five standard EEG frequency bands."""
    return {
        name: compute_band_power(eeg_samples, fs=fs, band=freq_range)
        for name, freq_range in BANDS.items()
    }
