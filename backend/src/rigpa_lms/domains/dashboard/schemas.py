"""domains/dashboard/schemas.py — Dashboard aggregate response models."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class ActiveGoalSummary(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    priority: int
    updated_at: datetime


class RecentPracticeSession(BaseModel):
    id: uuid.UUID
    practice_type: str
    duration_minutes: int | None
    quality_score: float | None
    created_at: datetime


class SystemHealthSummary(BaseModel):
    database: str
    redis: str
    neo4j: str
    llm: str
    overall: str


class EEGStatusSummary(BaseModel):
    connected: bool
    session_active: bool
    quality: str | None = None


class DashboardPayload(BaseModel):
    user_id: uuid.UUID
    active_goals: list[ActiveGoalSummary]
    recent_practice_sessions: list[RecentPracticeSession]
    system_health: SystemHealthSummary
    eeg_status: EEGStatusSummary
    practice_streak_days: int
    total_goals_completed: int
    generated_at: datetime
