"""Kernel domain event schemas — v1 (Phase 1)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["KernelBootPayload", "KernelDegradedPayload"]


class KernelBootPayload(BaseModel):
    """``kernel.boot`` — emitted once by ``rigpa.main`` lifespan startup."""

    model_config = ConfigDict(extra="forbid")

    kernel_version: str = Field(min_length=1)
    plugins_loaded: list[str] = Field(default_factory=list)
    identity_owner: str = Field(min_length=1)
    boot_timestamp: datetime


class KernelDegradedPayload(BaseModel):
    """``kernel.degraded`` — emitted by ``core/health.py`` on subsystem failure."""

    model_config = ConfigDict(extra="forbid")

    subsystem: str = Field(min_length=1, description="e.g. llm_gateway, event_bus, db")
    reason: str = Field(min_length=1)
    severity: Literal["warning", "critical"]
    detected_at: datetime
