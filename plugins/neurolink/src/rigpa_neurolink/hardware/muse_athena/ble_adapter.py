"""Muse S Athena BLE adapter (OpenMuse) — §5.6.

Key differences from the Gen 1 adapter:
- Launches ``OpenMuse stream`` (not ``muselsl``) as a subprocess.
- 8-channel EEG: TP9, AF7, AF8, TP10, AUX1-AUX4.
- Creates **two** LSL inlets: one for EEG, one optional for fNIRS.
- Uses a 45-second connection timeout (BLE 5.3 discovery is slower).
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
from rigpa_neurolink.hardware.muse_athena.fnirs import FNIRSDecoder

log = logging.getLogger(__name__)

_EEG_CHANNELS = ["TP9", "AF7", "AF8", "TP10", "AUX1", "AUX2", "AUX3", "AUX4"]
_CONNECT_TIMEOUT_S: float = 45.0
_LSL_RESOLVE_TIMEOUT_S: float = 1.0


class AthenaBlueAdapter(HardwareAdapter):
    """Muse S Athena adapter: spawns OpenMuse and consumes its LSL outlets.

    Spawns ``OpenMuse stream`` as a subprocess, waits up to 45 s for
    the LSL EEG outlet to appear, then optionally attaches a second inlet
    for fNIRS data.  Both inlets are drained by a single background task.

    Parameters
    ----------
    address:
        Optional BLE MAC address for direct connection.
    """

    def __init__(self, address: Optional[str] = None) -> None:
        self._address = address
        self._proc: Optional[subprocess.Popen] = None  # type: ignore[type-arg]
        self._eeg_inlet = None   # pylsl.StreamInlet for EEG
        self._fnirs_inlet = None  # pylsl.StreamInlet for fNIRS (optional)
        self._pump_task: Optional[asyncio.Task] = None  # type: ignore[type-arg]
        self._latest_sample: Optional[EEGSample] = None
        self._connected: bool = False
        self._fnirs_decoder = FNIRSDecoder()

    @property
    def device_model(self) -> DeviceModel:
        return DeviceModel.MUSE_S_ATHENA

    @property
    def connection_method(self) -> ConnectionMethod:
        return ConnectionMethod.BLE

    async def connect(self, address: Optional[str] = None) -> None:
        import pylsl  # lazy import

        addr = address or self._address
        cmd = ["OpenMuse", "stream"]
        if addr:
            cmd += ["--address", addr]

        log.info("Launching OpenMuse: %s", " ".join(cmd))
        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # --- Wait for EEG LSL outlet (up to 45 s) ----------------------
        deadline = time.monotonic() + _CONNECT_TIMEOUT_S
        eeg_streams = []
        while time.monotonic() < deadline:
            eeg_streams = pylsl.resolve_stream("type", "EEG", timeout=_LSL_RESOLVE_TIMEOUT_S)
            if eeg_streams:
                break
            await asyncio.sleep(0.2)

        if not eeg_streams:
            self._proc.kill()
            raise ConnectionError(
                f"No LSL EEG outlet found within {_CONNECT_TIMEOUT_S}s. "
                "Is the Muse S Athena powered on and BLE 5.3 available?"
            )

        self._eeg_inlet = pylsl.StreamInlet(eeg_streams[0])

        # --- Optionally attach fNIRS inlet (best-effort) ---------------
        try:
            fnirs_streams = pylsl.resolve_stream("type", "fNIRS", timeout=2.0)
            if fnirs_streams:
                self._fnirs_inlet = pylsl.StreamInlet(fnirs_streams[0])
                log.info("Athena fNIRS inlet attached.")
        except Exception:  # noqa: BLE001
            log.info("No fNIRS stream found — running EEG-only.")

        self._connected = True
        log.info("AthenaBlueAdapter connected — starting background pump task.")
        self._pump_task = asyncio.create_task(self._run_inlet_pump())

    async def disconnect(self) -> None:
        self._connected = False

        if self._pump_task and not self._pump_task.done():
            self._pump_task.cancel()
            try:
                await self._pump_task
            except asyncio.CancelledError:
                pass

        for inlet in (self._eeg_inlet, self._fnirs_inlet):
            if inlet is not None:
                try:
                    inlet.close_stream()
                except Exception:
                    pass
        self._eeg_inlet = None
        self._fnirs_inlet = None

        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None

        log.info("AthenaBlueAdapter disconnected.")

    async def read_sample(self) -> EEGSample:
        if self._latest_sample is None:
            raise RuntimeError("No EEG sample available yet. Is the device connected?")
        return self._latest_sample

    def is_connected(self) -> bool:
        return self._connected

    async def _run_inlet_pump(self) -> None:
        loop = asyncio.get_running_loop()
        while self._connected:
            try:
                eeg_sample, ts = await loop.run_in_executor(
                    None, lambda: self._eeg_inlet.pull_sample(timeout=0.1)
                )
                if eeg_sample is not None:
                    channels = dict(zip(_EEG_CHANNELS, eeg_sample, strict=False))

                    # --- fNIRS (non-blocking, best-effort) -----------------
                    fnirs_data: dict[str, float] | None = None
                    if self._fnirs_inlet is not None:
                        raw_fnirs, _ = await loop.run_in_executor(
                            None, lambda: self._fnirs_inlet.pull_sample(timeout=0.0)
                        )
                        if raw_fnirs:
                            fnirs_data = self._fnirs_decoder.decode(raw_fnirs)

                    self._latest_sample = EEGSample(
                        timestamp=ts if ts and ts > 0 else time.time(),
                        channels=channels,
                        battery_pct=0.0,
                        device_model=DeviceModel.MUSE_S_ATHENA,
                        fnirs=fnirs_data,
                    )
            except asyncio.CancelledError:
                break
            except Exception as exc:  # noqa: BLE001
                log.warning("Athena LSL pull error: %s", exc)
                await asyncio.sleep(0.05)
