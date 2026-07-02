"""NeuroLink service — async business logic layer — §5.8.

The :class:`NeuroLinkService` wraps the :class:`EEGHub` with high-level
async methods that the router calls.  All band-power computation happens
here so that the router stays a thin HTTP adapter.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from rigpa_neurolink.schemas import (
    BandPowerResponse,
    CalibrationResponse,
    EEGStateResponse,
)

if TYPE_CHECKING:
    from rigpa_neurolink.hub import EEGHub

log = logging.getLogger(__name__)


class NeuroLinkService:
    """Async service wrapping :class:`EEGHub` for the FastAPI router.

    Parameters
    ----------
    hub:
        The shared :class:`EEGHub` instance.
    """

    def __init__(self, hub: EEGHub) -> None:
        self._hub = hub

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------

    async def get_current_state(self) -> EEGStateResponse:
        """Return a snapshot of the current EEG session state."""
        snap = self._hub.snapshot()
        return EEGStateResponse(
            connected=snap["connected"],
            has_data=snap["has_data"],
            focus=snap["focus"],
            fatigue=snap["fatigue"],
            focus_state=snap["focus_state"],
            baseline_alpha=snap.get("baseline_alpha"),
        )

    # ------------------------------------------------------------------
    # Band powers
    # ------------------------------------------------------------------

    async def get_band_powers(self, channel: str = "TP9") -> BandPowerResponse:
        """Compute current band powers from the most recent EEG sample.

        Parameters
        ----------
        channel:
            Channel name to use for computation.  Defaults to ``"TP9"``.

        Returns
        -------
        BandPowerResponse
            Band power values, or an error message if no data is available.
        """
        sample = self._hub.get_latest()
        if sample is None:
            return BandPowerResponse(channel=channel, error="No EEG data available yet")

        if channel not in sample.channels:
            return BandPowerResponse(
                channel=channel,
                error=f"Channel '{channel}' not present in latest sample. "
                      f"Available: {list(sample.channels.keys())}",
            )

        try:
            from rigpa_neurolink.hardware.muse_s.compute import compute_all_bands

            # We only have a single sample here; for production the service
            # should buffer recent samples.  Single-sample DSP returns
            # reasonable approximations via Welch with short segments.
            band_powers = compute_all_bands([sample.channels[channel]])
            return BandPowerResponse(
                channel=channel,
                **band_powers,
            )
        except Exception as exc:  # noqa: BLE001
            log.exception("Band power computation failed: %s", exc)
            return BandPowerResponse(channel=channel, error=str(exc))

    # ------------------------------------------------------------------
    # Calibration
    # ------------------------------------------------------------------

    async def start_calibration(self, adapter) -> CalibrationResponse:  # adapter: HardwareAdapter
        """Launch a :class:`~rigpa_neurolink.calibration.CalibrationSession`.

        This method is intentionally **not** awaited to completion inside
        the HTTP request cycle — it starts the calibration background task
        and returns immediately with ``status="started"``.

        The caller can poll ``/status`` to detect when
        ``baseline_alpha`` becomes non-``None``.
        """
        import asyncio

        from rigpa_neurolink.calibration import CalibrationSession

        session = CalibrationSession(self._hub)
        asyncio.create_task(session.run(adapter))
        return CalibrationResponse(status="started")
