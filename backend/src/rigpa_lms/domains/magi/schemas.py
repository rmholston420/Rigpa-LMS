"""
rigpa_lms.domains.magi.schemas — Pydantic v2 models for MAGI deliberation.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict


class DeliberationRequest(BaseModel):
    question: str
    context: Optional[Dict[str, Any]] = None


# Legacy alias
DeliberateRequest = DeliberationRequest


class AgentVote(BaseModel):
    agent: str
    response: str


class MAGIDecision(BaseModel):
    question: str
    votes: List[AgentVote]
    synthesis: str
    decision: str
    confidence: str  # "high" | "medium" | "low"


class MAGIDecisionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    question: str
    caspar_response: Optional[str]
    balthasar_response: Optional[str]
    melchior_response: Optional[str]
    synthesis: Optional[str]
    decision: Optional[str]
    confidence: Optional[str]
    created_at: datetime
    updated_at: datetime


# Legacy alias
DeliberationResponse = MAGIDecisionResponse
