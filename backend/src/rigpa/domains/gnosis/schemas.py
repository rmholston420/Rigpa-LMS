"""
rigpa.domains.gnosis.schemas — Pydantic v2 models for gnosis/research.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict


class ResearchStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class ResearchRequest(BaseModel):
    question: str
    store_to_memory: bool = True


class ResearchJob(BaseModel):
    job_id: str
    status: ResearchStatus
    question: str
    sub_questions: List[str] = []
    synthesis: Optional[str] = None
    verified_claims: List[str] = []
    error: Optional[str] = None
    created_at: datetime
