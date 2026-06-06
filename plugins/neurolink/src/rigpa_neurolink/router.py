"""Neurolink combined router.

Merges v2 sources:
  - neurolink/calibration_router.py
  - neurolink/session_mgr_router.py

All endpoints served under /neurolink/.
Hardware interaction uses MockAdapter in tests (never real hardware).
"""
from __future__ import annotations

import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from rigpa.core.auth.middleware import require_auth

router = APIRouter(prefix="/neurolink", tags=["neurolink"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class CalibrationStartRequest(BaseModel):
    device_id: str
    channel_count: int = Field(8, ge=1, le=256)
    sample_rate: float = Field(250.0, gt=0)
    duration_seconds: float = Field(30.0, gt=0)


class CalibrationResponse(BaseModel):
    calibration_id: uuid.UUID
    device_id: str
    status: str
    metrics: Optional[dict[str, Any]] = None


class SessionStartRequest(BaseModel):
    device_id: str
    protocol: str = "default"
    parameters: dict[str, Any] = Field(default_factory=dict)


class SessionResponse(BaseModel):
    session_id: uuid.UUID
    device_id: str
    protocol: str
    status: str


class StreamChunk(BaseModel):
    session_id: uuid.UUID
    timestamp: float
    channels: list[list[float]]


# ---------------------------------------------------------------------------
# Calibration endpoints
# ---------------------------------------------------------------------------


@router.post("/calibrate", response_model=CalibrationResponse, status_code=status.HTTP_202_ACCEPTED)
async def start_calibration(
    payload: CalibrationStartRequest,
    _: dict = Depends(require_auth),
) -> CalibrationResponse:
    """Begin EEG device calibration."""
    return CalibrationResponse(
        calibration_id=uuid.uuid4(),
        device_id=payload.device_id,
        status="running",
    )


@router.get("/calibrate/{calibration_id}", response_model=CalibrationResponse)
async def get_calibration_status(
    calibration_id: uuid.UUID,
    _: dict = Depends(require_auth),
) -> CalibrationResponse:
    """Get calibration status."""
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Calibration not found")


@router.post("/calibrate/{calibration_id}/cancel", response_model=CalibrationResponse)
async def cancel_calibration(
    calibration_id: uuid.UUID,
    _: dict = Depends(require_auth),
) -> CalibrationResponse:
    """Cancel an in-progress calibration."""
    return CalibrationResponse(
        calibration_id=calibration_id,
        device_id="unknown",
        status="cancelled",
    )


# ---------------------------------------------------------------------------
# Session management endpoints
# ---------------------------------------------------------------------------


@router.post("/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    payload: SessionStartRequest,
    _: dict = Depends(require_auth),
) -> SessionResponse:
    """Start a new EEG acquisition session."""
    return SessionResponse(
        session_id=uuid.uuid4(),
        device_id=payload.device_id,
        protocol=payload.protocol,
        status="active",
    )


@router.get("/sessions", response_model=list[SessionResponse])
async def list_sessions(
    _: dict = Depends(require_auth),
) -> list[SessionResponse]:
    """List all active sessions."""
    return []


@router.get("/sessions/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: uuid.UUID,
    _: dict = Depends(require_auth),
) -> SessionResponse:
    """Get session details."""
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def stop_session(
    session_id: uuid.UUID,
    _: dict = Depends(require_auth),
) -> None:
    """Stop and close a session."""
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")


@router.get("/health", status_code=status.HTTP_200_OK)
async def neurolink_health() -> dict[str, str]:
    """Neurolink plugin health check."""
    return {"plugin": "neurolink", "status": "ok"}
