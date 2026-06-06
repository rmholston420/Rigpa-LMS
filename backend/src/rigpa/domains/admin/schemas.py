"""domains/admin/schemas.py — Admin request/response models."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class AdminUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    username: str
    is_active: bool
    is_superuser: bool
    created_at: datetime
    updated_at: datetime


# Legacy alias
UserAdminResponse = AdminUserResponse


class SystemStats(BaseModel):
    total_users: int
    active_users: int
    total_goals: int
    running_goals: int
    total_practice_sessions: int
    total_agents: int


class FeatureFlag(BaseModel):
    name: str
    enabled: bool
    description: str | None = None


class FeatureFlagUpdate(BaseModel):
    enabled: bool


class CacheFlushResponse(BaseModel):
    flushed: bool
    keys_removed: int
