"""Muse S Gen 1 LSL consumer adapter — §5.5 (LSL variant).

Assumes muselsl is **already streaming** (started externally, e.g. via
``muselsl stream`` in a separate terminal).  This adapter only creates a
``StreamInlet`` — it does NOT spawn a subprocess.
"""
from __future__ import annotations

import asyncio
import logging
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
_RESOLVE_TIMEOUT_S: float = 10.0


class MuseSLslAdapter(HardwareAdapter):
    """Connect to an **existing** muselsl LSL outlet (no subprocess spawn).

    Use this adapter when muselsl is managed externally (e.g. started by a
    systemd user service or a helper script) and the Python process should
    only act as a consumer.
    """

    def __init__(self) -> None:
        self._inlet = None  # pylsl.StreamInlet — late import
        self._pump_task: Optional[asyncio.Task] = None  # type: ignore[type-arg]
        self._latest_sample: Optional[EEGSample] = None
        self._connected: bool = False

    @property
    def device_model(self) -> DeviceModel:
        return DeviceModel.MUSE_S_GEN1

    @property
    def connection_method(self) -> ConnectionMethod:
        return ConnectionMethod.LSL

    async def connect(self, address: Optional[str] = None) -> None:  # noqa: ARG002
        """Resolve the LSL EEG stream and open an inlet."""
        import pylsl  # lazy import

        log.info("Resolving LSL EEG stream (timeout=%ss)...", _RESOLVE_TIMEOUT_S)
        loop = asyncio.get_running_loop()
        streams = await loop.run_in_executor(
            None,
            lambda: pylsl.resolve_stream("type", "EEG", timeout=_RESOLVE_TIMEOUT_S),
        )

        if not streams:
            raise ConnectionError(
                f"No LSL EEG stream found within {_RESOLVE_TIMEOUT_S}s. "
                "Ensure muselsl is running and streaming."
            )

        self._inlet = pylsl.StreamInlet(streams[0])
        self._connected = True
        log.info("MuseSLslAdapter connected to existing LSL outlet.")
        self._pump_task = asyncio.create_task(self._run_inlet_pump())

    async def disconnect(self) -> None:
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

        log.info("MuseSLslAdapter disconnected.")

    async def read_sample(self) -> EEGSample:
        if self._latest_sample is None:
            raise RuntimeError("No EEG sample available yet. Is muselsl streaming?")
        return self._latest_sample

    def is_connected(self) -> bool:
        return self._connected

    async def _run_inlet_pump(self) -> None:
        loop = asyncio.get_running_loop()
        while self._connected:
            try:
                sample, ts = await loop.run_in_executor(
                    None, lambda: self._inlet.pull_sample(timeout=0.1)
                )
                if sample is not None:
                    channels = dict(zip(_CHANNEL_NAMES, sample, strict=True))
                    self._latest_sample = EEGSample(
                        timestamp=ts if ts and ts > 0 else time.time(),
                        channels=channels,
                        battery_pct=0.0,
                        device_model=DeviceModel.MUSE_S_GEN1,
                    )
            except asyncio.CancelledError:
                break
            except Exception as exc:  # noqa: BLE001
                log.warning("LSL inlet pull error: %s", exc)
                await asyncio.sleep(0.05)
