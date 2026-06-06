"""NeuroLink FastAPI router — mounted at ``/api/v1/plugins/neurolink/`` — §5.8.

Endpoints
---------
GET  /status        — current EEG state snapshot
GET  /band-powers   — current frequency band powers
POST /calibrate     — start a 60-second calibration session
WS   /stream        — real-time 4 Hz EEG state stream (WebSocket)
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Optional

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect

from rigpa_neurolink.hub import EEGHub
from rigpa_neurolink.schemas import (
    BandPowerResponse,
    CalibrationResponse,
    EEGStateResponse,
)
from rigpa_neurolink.service import NeuroLinkService

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/plugins/neurolink", tags=["neurolink"])

# ---------------------------------------------------------------------------
# Dependency helpers — populated by NeuroLinkPlugin.setup()
# ---------------------------------------------------------------------------
_hub: Optional[EEGHub] = None
_adapter = None  # HardwareAdapter — set by plugin setup


def _get_service() -> NeuroLinkService:
    if _hub is None:
        raise RuntimeError("NeuroLink plugin has not been initialised.")
    return NeuroLinkService(_hub)


# ---------------------------------------------------------------------------
# HTTP endpoints
# ---------------------------------------------------------------------------


@router.get("/status", response_model=EEGStateResponse)
async def get_status(
    service: NeuroLinkService = Depends(_get_service),
) -> EEGStateResponse:
    """Return a snapshot of the current EEG session state."""
    return await service.get_current_state()


@router.get("/band-powers", response_model=BandPowerResponse)
async def get_band_powers(
    channel: str = Query(default="TP9", description="EEG channel name"),
    service: NeuroLinkService = Depends(_get_service),
) -> BandPowerResponse:
    """Return current EEG frequency band powers for the specified channel."""
    return await service.get_band_powers(channel=channel)


@router.post("/calibrate", response_model=CalibrationResponse)
async def start_calibration(
    service: NeuroLinkService = Depends(_get_service),
) -> CalibrationResponse:
    """Start a 60-second resting-state calibration session.

    Returns immediately with ``status="started"``; the calibration runs
    in the background.  Poll ``/status`` and watch for
    ``baseline_alpha`` becoming non-null to detect completion.
    """
    if _adapter is None:
        return CalibrationResponse(
            status="error",
            baseline_alpha=None,
        )
    return await service.start_calibration(_adapter)


# ---------------------------------------------------------------------------
# WebSocket: real-time EEG state stream
# ---------------------------------------------------------------------------


@router.websocket("/stream")
async def eeg_stream(websocket: WebSocket) -> None:
    """Real-time EEG state stream at 4 Hz.

    Each message is a JSON object identical to the ``/status`` response.
    The connection remains open until the client disconnects.
    """
    await websocket.accept()
    log.info("EEG WebSocket client connected: %s", websocket.client)
    try:
        while True:
            if _hub is not None:
                payload = _hub.snapshot()
                await websocket.send_text(json.dumps(payload))
            await asyncio.sleep(0.25)  # 4 Hz
    except WebSocketDisconnect:
        log.info("EEG WebSocket client disconnected.")
    except Exception as exc:  # noqa: BLE001
        log.warning("EEG WebSocket error: %s", exc)


# ---------------------------------------------------------------------------
# Module-level setter called by NeuroLinkPlugin.setup()
# ---------------------------------------------------------------------------


def configure(hub: EEGHub, adapter) -> None:  # adapter: HardwareAdapter
    """Inject the shared hub and adapter into this module's global state."""
    global _hub, _adapter  # noqa: PLW0603
    _hub = hub
    _adapter = adapter
