"""
rigpa_lms.domains.practice.schemas — Pydantic v2 models.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class PracticeSessionCreate(BaseModel):
    practice_type: str
    duration_minutes: Optional[int] = None
    notes: Optional[str] = None
    eeg_session_id: Optional[str] = None
    quality_score: Optional[float] = None


class PracticeSessionUpdate(BaseModel):
    practice_type: Optional[str] = None
    duration_minutes: Optional[int] = None
    notes: Optional[str] = None
    quality_score: Optional[float] = None


class PracticeSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    practice_type: str
    duration_minutes: Optional[int]
    notes: Optional[str]
    eeg_session_id: Optional[str]
    quality_score: Optional[float]
    created_at: datetime
    updated_at: datetime


class PracticeArcCreate(BaseModel):
    name: str
    description: Optional[str] = None
    target_sessions: Optional[int] = None


class PracticeArcResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    name: str
    description: Optional[str]
    target_sessions: Optional[int]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PracticeStats(BaseModel):
    total_sessions: int
    total_minutes: int
    average_quality: Optional[float]
    active_arcs: int
