"""
rigpa.domains.gnosis.schemas — Pydantic v2 models for the Gnosis research pipeline.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field as dc_field
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ResearchStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class ResearchRequest(BaseModel):
    question: str = Field(..., description="Research question to investigate")
    depth: int = Field(default=3, ge=1, le=10)
    context: dict[str, Any] = Field(default_factory=dict)


class ResearchJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    question: str
    status: ResearchStatus
    stages_completed: list[str] = Field(default_factory=list)
    result_json: dict[str, Any] | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


@dataclass
class ResearchJob:
    """Internal mutable pipeline job state — not the API response schema."""

    id: str
    user_id: str
    question: str
    status: ResearchStatus = ResearchStatus.pending
    sub_questions: list[str] = dc_field(default_factory=list)
    synthesis: str = ""
    verified_claims: list[str] = dc_field(default_factory=list)
    error: str = ""
    #: Rich result mapping produced by the plugin 6-stage graph run
    #: (Slice 2B). When populated, ``service.get_research`` returns this
    #: verbatim as the API ``result_json``; ``None`` uses the legacy path.
    result_json: dict[str, Any] | None = None
