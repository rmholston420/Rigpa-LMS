"""MockAdapter — synthetic EEG data for tests and development — §5.4.

This adapter requires **no hardware**.  It generates plausible alpha-band
EEG signal with Gaussian noise so that all downstream signal-processing
code (band-power, focus classification, fatigue detection) can be exercised
without a physical Muse headset.

The ``MockAdapter`` is the **only** adapter used in the automated test
suite.  Real hardware adapters (MuseSBleAdapter, AthenaBlueAdapter) are
never imported in test paths.
"""
from __future__ import annotations

import asyncio
import math
import random
import time

from rigpa_neurolink.hardware.base import (
    ConnectionMethod,
    DeviceModel,
    EEGSample,
    HardwareAdapter,
)


class MockAdapter(HardwareAdapter):
    """Synthetic EEG adapter for testing and development.

    Generates a simulated 10 Hz alpha wave with Gaussian noise across
    the standard Muse S channel set.  When *device_model* is
    :attr:`DeviceModel.MUSE_S_ATHENA` the adapter also generates four
    AUX channels and synthetic fNIRS (oxy/deoxy) data.

    Parameters
    ----------
    device_model:
        Which device model to emulate.  Defaults to Gen 1.
    """

    def __init__(self, device_model: DeviceModel = DeviceModel.MUSE_S_GEN1) -> None:
        self._device_model = device_model
        self._connected: bool = False
        self._t: float = 0.0  # Internal time counter for waveform continuity

    # ------------------------------------------------------------------
    # HardwareAdapter properties
    # ------------------------------------------------------------------

    @property
    def device_model(self) -> DeviceModel:
        return self._device_model

    @property
    def connection_method(self) -> ConnectionMethod:
        return ConnectionMethod.MOCK

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def connect(self, address: str | None = None) -> None:  # noqa: ARG002
        """Simulate connection (instant, no hardware required)."""
        await asyncio.sleep(0)  # Yield to event loop for realistic async behaviour
        self._connected = True

    async def disconnect(self) -> None:
        """Simulate disconnection."""
        await asyncio.sleep(0)
        self._connected = False

    # ------------------------------------------------------------------
    # Data generation
    # ------------------------------------------------------------------

    async def read_sample(self) -> EEGSample:
        """Return one synthetic EEG sample.

        Signal model:
        - Base: 10 Hz sinusoid with 20 μV amplitude (alpha band)
        - Noise: Gaussian σ=2 μV
        - Per-channel amplitude variation: ±10 %
        """
        self._t += 0.25  # Advance time counter (4 Hz polling → 0.25 s / sample)

        # --- Core alpha signal -----------------------------------------
        alpha = math.sin(2.0 * math.pi * 10.0 * self._t) * 20.0  # 10 Hz, 20 μV
        noise = random.gauss(0.0, 2.0)
        val: float = alpha + noise

        # --- Standard 4-channel set (Gen 1 and Athena) -----------------
        channels: dict[str, float] = {
            "TP9":  val,
            "AF7":  val * 0.9,
            "AF8":  val * 1.1,
            "TP10": val * 0.95,
        }

        # --- Athena: 4 additional AUX channels -------------------------
        if self._device_model == DeviceModel.MUSE_S_ATHENA:
            channels.update({
                "AUX1": val * 0.8,
                "AUX2": val * 0.7,
                "AUX3": val * 0.6,
                "AUX4": val * 0.5,
            })

        # --- Athena: synthetic fNIRS -----------------------------------
        fnirs: dict[str, float] | None = None
        if self._device_model == DeviceModel.MUSE_S_ATHENA:
            fnirs = {
                "oxy":   70.0 + random.gauss(0.0, 1.0),
                "deoxy": 30.0 + random.gauss(0.0, 0.5),
            }

        return EEGSample(
            timestamp=time.time(),
            channels=channels,
            battery_pct=85.0,
            device_model=self._device_model,
            fnirs=fnirs,
        )

    def is_connected(self) -> bool:
        return self._connected
