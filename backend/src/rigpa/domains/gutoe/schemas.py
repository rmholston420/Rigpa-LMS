"""domains/gutoe/schemas.py — GUTOE request/response models."""
from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ResearchStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class SynthesisStage(str, Enum):
    physics = "physics"
    biology = "biology"
    consciousness = "consciousness"
    emergence = "emergence"


# ── Hypothesis ─────────────────────────────────────────────────────────────────────────────

class HypothesisCreate(BaseModel):
    title: str = Field(..., max_length=500)
    description: str
    domain: str = Field(..., description="e.g. physics, biology, consciousness")
    axioms: list[str] = Field(default_factory=list)
    context: dict[str, Any] = Field(default_factory=dict)


class HypothesisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    description: str
    domain: str
    axioms: list[str]
    context: dict[str, Any]
    verification_score: float | None
    is_falsified: bool
    created_at: datetime
    updated_at: datetime


class VerificationResponse(BaseModel):
    hypothesis_id: uuid.UUID
    score: float
    is_falsified: bool
    contradictions: list[str] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)
    reasoning: str = ""


# ── Synthesis Job ─────────────────────────────────────────────────────────────────────

class SynthesisRequest(BaseModel):
    question: str = Field(..., description="Cross-domain research question")
    stages: list[SynthesisStage] = Field(
        default_factory=lambda: list(SynthesisStage)
    )
    depth: int = Field(default=3, ge=1, le=10)


# Legacy alias
SynthesisJobCreate = SynthesisRequest


class SynthesisJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    question: str
    status: ResearchStatus
    stages_completed: list[str]
    result_json: dict[str, Any] | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime


# ── Axiom ─────────────────────────────────────────────────────────────────────────────────

class AxiomResponse(BaseModel):
    id: str
    statement: str
    domain: str
    is_immutable: bool
