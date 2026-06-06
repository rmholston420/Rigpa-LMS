"""Neurolink combined router.

Merges v2 endpoints from:
  - neurolink/calibration_router.py
  - neurolink/session_mgr_router.py

Mount point registered via NeurolinkPlugin.startup().
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/neurolink", tags=["neurolink"])

# ---------------------------------------------------------------------------
# In-memory stores (replace with persistent DB in production)
# ---------------------------------------------------------------------------
_sessions: dict[str, dict[str, Any]] = {}
_calibrations: dict[str, dict[str, Any]] = {}


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class SessionCreate(BaseModel):
    device_id: str
    subject_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class SessionResponse(BaseModel):
    id: str
    device_id: str
    subject_id: str | None
    status: str
    metadata: dict[str, Any]
    created_at: datetime
    ended_at: datetime | None = None


class CalibrationCreate(BaseModel):
    session_id: str
    channel_count: int = Field(default=8, ge=1, le=256)
    sample_rate_hz: float = Field(default=256.0, gt=0)
    parameters: dict[str, Any] = Field(default_factory=dict)


class CalibrationResponse(BaseModel):
    id: str
    session_id: str
    channel_count: int
    sample_rate_hz: float
    status: str
    parameters: dict[str, Any]
    result: dict[str, Any] | None
    created_at: datetime


# ---------------------------------------------------------------------------
# Session endpoints  (from neurolink/session_mgr_router.py)
# ---------------------------------------------------------------------------


@router.post("/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(body: SessionCreate) -> SessionResponse:
    """Open a new EEG recording session."""
    sid = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    record: dict[str, Any] = {
        "id": sid,
        "device_id": body.device_id,
        "subject_id": body.subject_id,
        "status": "open",
        "metadata": body.metadata,
        "created_at": now,
        "ended_at": None,
    }
    _sessions[sid] = record
    logger.info("Neurolink session created: %s", sid)
    return SessionResponse(**record)


@router.get("/sessions", response_model=list[SessionResponse])
async def list_sessions() -> list[SessionResponse]:
    return [SessionResponse(**s) for s in _sessions.values()]


@router.get("/sessions/{session_id}", response_model=SessionResponse)
async def get_session(session_id: str) -> SessionResponse:
    s = _sessions.get(session_id)
    if s is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return SessionResponse(**s)


@router.post("/sessions/{session_id}/end", response_model=SessionResponse)
async def end_session(session_id: str) -> SessionResponse:
    s = _sessions.get(session_id)
    if s is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if s["status"] != "open":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Session is not open")
    s["status"] = "closed"
    s["ended_at"] = datetime.now(timezone.utc)
    return SessionResponse(**s)


# ---------------------------------------------------------------------------
# Calibration endpoints  (from neurolink/calibration_router.py)
# ---------------------------------------------------------------------------


@router.post("/calibrations", response_model=CalibrationResponse, status_code=status.HTTP_201_CREATED)
async def create_calibration(body: CalibrationCreate) -> CalibrationResponse:
    """Start a calibration run for an open session."""
    if body.session_id not in _sessions:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    cal_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    record: dict[str, Any] = {
        "id": cal_id,
        "session_id": body.session_id,
        "channel_count": body.channel_count,
        "sample_rate_hz": body.sample_rate_hz,
        "status": "pending",
        "parameters": body.parameters,
        "result": None,
        "created_at": now,
    }
    _calibrations[cal_id] = record
    return CalibrationResponse(**record)


@router.post("/calibrations/{cal_id}/complete", response_model=CalibrationResponse)
async def complete_calibration(cal_id: str) -> CalibrationResponse:
    """Mark a calibration as complete and attach a mock result."""
    cal = _calibrations.get(cal_id)
    if cal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Calibration not found")
    cal["status"] = "completed"
    cal["result"] = {"baseline_uv": 12.4, "impedance_ok": True, "channels_active": cal["channel_count"]}
    return CalibrationResponse(**cal)


@router.get("/calibrations/{cal_id}", response_model=CalibrationResponse)
async def get_calibration(cal_id: str) -> CalibrationResponse:
    cal = _calibrations.get(cal_id)
    if cal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Calibration not found")
    return CalibrationResponse(**cal)
