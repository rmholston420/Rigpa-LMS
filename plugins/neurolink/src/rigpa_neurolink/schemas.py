"""Pydantic response schemas for the NeuroLink API."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class EEGStateResponse(BaseModel):
    """Snapshot of the current EEG session state."""

    connected: bool = Field(description="True if hardware is currently connected")
    has_data: bool = Field(description="True if at least one sample has been received")
    focus: float = Field(ge=0.0, le=1.0, description="Normalised focus score [0, 1]")
    fatigue: float = Field(ge=0.0, le=1.0, description="Normalised fatigue score [0, 1]")
    focus_state: str = Field(description="Discrete focus classification")
    baseline_alpha: Optional[float] = Field(
        default=None, description="Per-subject baseline alpha power (\u03bcV\u00b2/Hz) from calibration"
    )


class BandPowerResponse(BaseModel):
    """Current EEG frequency band powers."""

    channel: str = Field(description="Channel used for band-power computation")
    delta: Optional[float] = None
    theta: Optional[float] = None
    alpha: Optional[float] = None
    beta: Optional[float] = None
    gamma: Optional[float] = None
    error: Optional[str] = Field(default=None, description="Error message if computation failed")


class CalibrationResponse(BaseModel):
    """Result of a calibration session."""

    status: str = Field(description="\"started\" or \"complete\"")
    baseline_alpha: Optional[float] = Field(
        default=None, description="Computed baseline alpha power after completion"
    )
    duration_s: Optional[float] = None
    n_samples: Optional[int] = None


class PluginHealthResponse(BaseModel):
    """Health data reported by the NeuroLink plugin."""

    status: str
    hardware_connected: bool
    adapter: Optional[str] = None
    error: Optional[str] = None
