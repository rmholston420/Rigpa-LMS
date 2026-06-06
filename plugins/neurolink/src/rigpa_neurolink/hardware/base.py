"""Hardware adapter ABC, EEGSample dataclass, and supporting enums — §5.3.

All concrete hardware adapters (Mock, MuseSBle, MuseSLsl, AthenaBlue)
must inherit from :class:`HardwareAdapter` and implement every abstract
method.  The :class:`EEGSample` dataclass is the single, canonical
data object that flows through the entire neurolink subsystem.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class DeviceModel(str, Enum):
    """Supported EEG headset models."""

    MUSE_S_GEN1 = "muse_s_gen1"
    """Muse S (Generation 1) — 4-channel EEG over BLE / LSL."""

    MUSE_S_ATHENA = "muse_s_athena"
    """Muse S Athena — 8-channel EEG + fNIRS over BLE 5.3 / OpenMuse LSL."""

    MOCK = "mock"
    """Software mock adapter — generates synthetic EEG data for tests."""


class ConnectionMethod(str, Enum):
    """Physical/logical connection method used by the adapter."""

    BLE = "ble"
    """Bluetooth Low Energy (direct GATT connection via bleak)."""

    LSL = "lsl"
    """Lab Streaming Layer consumer — connects to an existing LSL outlet."""

    MOCK = "mock"
    """In-process mock — no physical connection required."""


# ---------------------------------------------------------------------------
# EEGSample dataclass
# ---------------------------------------------------------------------------


@dataclass
class EEGSample:
    """A single EEG (and optionally fNIRS) sample from the hardware.

    Attributes
    ----------
    timestamp:
        UNIX epoch timestamp (seconds, float) from ``time.time()``.
    channels:
        Dict mapping channel name to raw ADC value.
        Gen 1: ``{"TP9", "AF7", "AF8", "TP10"}``.
        Athena: adds ``{"AUX1", "AUX2", "AUX3", "AUX4"}``.
    battery_pct:
        Battery charge percentage (0–100).
    device_model:
        The :class:`DeviceModel` that produced this sample.
    fnirs:
        Optional fNIRS data dict with ``"oxy"`` and ``"deoxy"`` keys.
        Only populated for :attr:`DeviceModel.MUSE_S_ATHENA`.
    """

    timestamp: float
    channels: dict[str, float]
    battery_pct: float
    device_model: DeviceModel
    fnirs: Optional[dict[str, float]] = field(default=None)

    def channel_values(self) -> list[float]:
        """Return channel values as an ordered list (alphabetical key sort)."""
        return [self.channels[k] for k in sorted(self.channels)]


# ---------------------------------------------------------------------------
# HardwareAdapter ABC
# ---------------------------------------------------------------------------


class HardwareAdapter(ABC):
    """Abstract base for all EEG hardware adapters.

    Concrete subclasses implement the three core async lifecycle methods
    (``connect``, ``disconnect``, ``read_sample``) and expose two read-only
    properties that describe the hardware configuration.

    The ``EEGPump`` is adapter-agnostic: it calls only the methods defined
    here, which means swapping from ``MockAdapter`` to ``MuseSBleAdapter``
    requires zero changes to the pump or hub.
    """

    # ------------------------------------------------------------------
    # Properties — must be implemented by every adapter
    # ------------------------------------------------------------------

    @property
    @abstractmethod
    def device_model(self) -> DeviceModel:
        """The device model this adapter communicates with."""
        ...

    @property
    @abstractmethod
    def connection_method(self) -> ConnectionMethod:
        """The physical/logical connection method used."""
        ...

    # ------------------------------------------------------------------
    # Lifecycle — must be implemented by every adapter
    # ------------------------------------------------------------------

    @abstractmethod
    async def connect(self, address: Optional[str] = None) -> None:
        """Establish a connection to the EEG device.

        Parameters
        ----------
        address:
            BLE MAC address (e.g. ``"00:55:DA:B7:12:34"``) or ``None``
            to let the adapter auto-discover the device.
        """
        ...

    @abstractmethod
    async def disconnect(self) -> None:
        """Gracefully disconnect from the EEG device."""
        ...

    @abstractmethod
    async def read_sample(self) -> EEGSample:
        """Read one :class:`EEGSample` from the device.

        This method must be non-blocking from the caller's perspective.
        Adapters that use synchronous LSL pulls must wrap them with
        ``asyncio.get_event_loop().run_in_executor()``.
        """
        ...

    @abstractmethod
    def is_connected(self) -> bool:
        """Return ``True`` if the adapter currently has a live connection."""
        ...

    def __repr__(self) -> str:
        return (
            f"<{self.__class__.__name__} "
            f"model={self.device_model.value!r} "
            f"method={self.connection_method.value!r} "
            f"connected={self.is_connected()}>"
        )
