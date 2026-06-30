"""Meditation domain event schemas — v1 (Phase 1)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["MeditationStateChangedPayload"]


class MeditationStateChangedPayload(BaseModel):
    """``meditation.state.changed`` — fired by neurolink BLE adapter (Phase 3)."""

    model_config = ConfigDict(extra="forbid")

    previous_state: str = Field(min_length=1, description="MeditationState value")
    new_state: str = Field(min_length=1, description="MeditationState value")
    session_id: str | None = None
    duration_seconds: float = Field(ge=0.0)
    changed_at: datetime
