"""
rigpa_lms.domains.goals.schemas — Pydantic v2 models for goals domain.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict


class GoalStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"
    paused = "paused"


class GoalCreate(BaseModel):
    title: str
    description: Optional[str] = None
    priority: int = 5
    context_json: Optional[Dict[str, Any]] = None


class GoalUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[int] = None
    status: Optional[GoalStatus] = None


class StepResult(BaseModel):
    step_number: int
    adapter_name: str
    status: str
    output: Optional[Any] = None
    error: Optional[str] = None


class ExecutionContext(BaseModel):
    goal_id: str
    user_id: str
    step_results: List[StepResult] = []
    metadata: Dict[str, Any] = {}


class GoalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    title: str
    description: Optional[str]
    status: str
    priority: int
    context_json: Optional[Dict[str, Any]]
    result_json: Optional[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime


class GoalStepResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    goal_id: str
    step_number: int
    adapter_name: str
    status: str
    input_json: Optional[Dict[str, Any]]
    output_json: Optional[Dict[str, Any]]
    error_message: Optional[str]
    created_at: datetime
    updated_at: datetime
