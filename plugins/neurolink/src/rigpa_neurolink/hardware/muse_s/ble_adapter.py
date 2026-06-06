"""Muse S Gen 1 BLE adapter — §5.5.

Launches ``muselsl stream`` as a subprocess, waits for the LSL outlet to
appear, then reads samples via a ``StreamInlet`` in a background asyncio
task.  The most recent sample is cached so that ``read_sample()`` is
always non-blocking from the caller's perspective.
"""
from __future__ import annotations

import asyncio
import logging
import subprocess
import time
from typing import Optional

from rigpa_neurolink.hardware.base import (
    ConnectionMethod,
    DeviceModel,
    EEGSample,
    HardwareAdapter,
)

log = logging.getLogger(__name__)

_CHANNEL_NAMES = ["TP9", "AF7", "AF8", "TP10"]
_CONNECT_TIMEOUT_S: float = 30.0
_LSL_RESOLVE_TIMEOUT_S: float = 1.0


class MuseSBleAdapter(HardwareAdapter):
    """Muse S Gen 1 adapter: spawns muselsl then consumes its LSL outlet.

    Parameters
    ----------
    address:
        Optional BLE MAC address.  When ``None``, muselsl auto-discovers
        the nearest Muse headset.
    """

    def __init__(self, address: Optional[str] = None) -> None:
        self._address = address
        self._proc: Optional[subprocess.Popen] = None  # type: ignore[type-arg]
        self._inlet = None  # pylsl.StreamInlet — late import
        self._pump_task: Optional[asyncio.Task] = None  # type: ignore[type-arg]
        self._latest_sample: Optional[EEGSample] = None
        self._connected: bool = False

    # ------------------------------------------------------------------
    # HardwareAdapter properties
    # ------------------------------------------------------------------

    @property
    def device_model(self) -> DeviceModel:
        return DeviceModel.MUSE_S_GEN1

    @property
    def connection_method(self) -> ConnectionMethod:
        return ConnectionMethod.BLE

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def connect(self, address: Optional[str] = None) -> None:
        """Start muselsl subprocess and wait for its LSL outlet."""
        import pylsl  # lazy import — not available in test environments

        addr = address or self._address
        cmd = ["muselsl", "stream"]
        if addr:
            cmd += ["--address", addr]

        log.info("Launching muselsl: %s", " ".join(cmd))
        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # --- Wait for LSL outlet ----------------------------------------
        deadline = time.monotonic() + _CONNECT_TIMEOUT_S
        streams = []
        while time.monotonic() < deadline:
            streams = pylsl.resolve_stream("type", "EEG", timeout=_LSL_RESOLVE_TIMEOUT_S)
            if streams:
                break
            await asyncio.sleep(0.2)

        if not streams:
            self._proc.kill()
            raise ConnectionError(
                f"No LSL EEG outlet found within {_CONNECT_TIMEOUT_S}s. "
                "Is the Muse S headset powered on and in range?"
            )

        self._inlet = pylsl.StreamInlet(streams[0])
        self._connected = True
        log.info("MuseSBleAdapter connected — starting background pump task.")

        # --- Background task that drains the LSL inlet ------------------
        self._pump_task = asyncio.create_task(self._run_inlet_pump())

    async def disconnect(self) -> None:
        """Stop the background pump and terminate the muselsl subprocess."""
        self._connected = False

        if self._pump_task and not self._pump_task.done():
            self._pump_task.cancel()
            try:
                await self._pump_task
            except asyncio.CancelledError:
                pass

        if self._inlet is not None:
            try:
                self._inlet.close_stream()
            except Exception:
                pass
            self._inlet = None

        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None

        log.info("MuseSBleAdapter disconnected.")

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------

    async def read_sample(self) -> EEGSample:
        """Return the most recently pulled LSL sample.

        Raises :exc:`RuntimeError` if no sample has been received yet.
        """
        if self._latest_sample is None:
            raise RuntimeError("No EEG sample available yet. Is the device connected?")
        return self._latest_sample

    def is_connected(self) -> bool:
        return self._connected

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    async def _run_inlet_pump(self) -> None:
        """Background coroutine: pull samples from LSL inlet in a tight loop."""
        loop = asyncio.get_running_loop()
        while self._connected:
            try:
                # run_in_executor avoids blocking the event loop.
                sample, ts = await loop.run_in_executor(
                    None, lambda: self._inlet.pull_sample(timeout=0.1)
                )
                if sample is not None:
                    channels = dict(zip(_CHANNEL_NAMES, sample, strict=True))
                    self._latest_sample = EEGSample(
                        timestamp=ts if ts and ts > 0 else time.time(),
                        channels=channels,
                        battery_pct=0.0,  # muselsl does not expose battery over LSL
                        device_model=DeviceModel.MUSE_S_GEN1,
                    )
            except asyncio.CancelledError:
                break
            except Exception as exc:  # noqa: BLE001
                log.warning("LSL inlet pull error: %s", exc)
                await asyncio.sleep(0.05)
