"""EEG pump — hardware-agnostic polling loop — §5.7.

The :class:`EEGPump` runs as a background ``asyncio.Task`` that calls
``adapter.read_sample()`` at a configurable rate, updates :class:`EEGHub`,
and optionally triggers band-power / fatigue recomputation.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Optional

from rigpa_neurolink.hardware.base import HardwareAdapter
from rigpa_neurolink.hub import EEGHub

log = logging.getLogger(__name__)

_DEFAULT_POLL_HZ: float = 4.0  # 4 samples / second


class EEGPump:
    """Hardware-agnostic EEG polling loop.

    Connects to *adapter*, then polls at *poll_hz* Hz in a background
    ``asyncio.Task``.  Each sample is forwarded to *hub* for downstream
    consumers.

    Parameters
    ----------
    adapter:
        A :class:`~rigpa_neurolink.hardware.base.HardwareAdapter` instance.
    hub:
        The :class:`~rigpa_neurolink.hub.EEGHub` to push samples into.
    poll_hz:
        Polling frequency in Hz.  Defaults to 4 Hz.
    address:
        Optional BLE MAC address passed through to ``adapter.connect()``.
    """

    def __init__(
        self,
        adapter: HardwareAdapter,
        hub: EEGHub,
        *,
        poll_hz: float = _DEFAULT_POLL_HZ,
        address: Optional[str] = None,
    ) -> None:
        self._adapter = adapter
        self._hub = hub
        self._poll_hz = poll_hz
        self._address = address
        self._task: Optional[asyncio.Task] = None  # type: ignore[type-arg]
        self._running: bool = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def start(self) -> None:
        """Connect to the hardware adapter and start the polling loop."""
        if self._running:
            return

        log.info(
            "EEGPump starting: adapter=%r poll_hz=%s",
            self._adapter,
            self._poll_hz,
        )
        await self._adapter.connect(self._address)
        self._running = True
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        """Stop the polling loop and disconnect from hardware."""
        self._running = False
        self._hub.mark_disconnected()

        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

        try:
            await self._adapter.disconnect()
        except Exception:  # noqa: BLE001
            pass

        log.info("EEGPump stopped.")

    def is_running(self) -> bool:
        """Return ``True`` if the pump is active."""
        return self._running

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    async def _run(self) -> None:
        """Polling coroutine — runs until cancelled or ``_running`` is False."""
        interval = 1.0 / self._poll_hz
        while self._running:
            try:
                sample = await self._adapter.read_sample()
                self._hub.update(sample)
            except asyncio.CancelledError:
                break
            except Exception as exc:  # noqa: BLE001
                log.warning("EEGPump read error: %s", exc)

            await asyncio.sleep(interval)
