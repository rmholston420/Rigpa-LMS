"""goals/schemas.py — Pydantic v2 schemas for goals domain."""
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class GoalStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"
    paused = "paused"


class ExecutionContext(BaseModel):
    adapter_sequence: list[str] = []
    max_steps: int = 10
    timeout_seconds: float = 300.0
    extra: dict[str, Any] = {}


class StepResult(BaseModel):
    step_number: int
    adapter_name: str
    status: str
    output: Optional[Any] = None
    error: Optional[str] = None


class GoalCreate(BaseModel):
    title: str
    description: Optional[str] = None
    priority: int = 5
    context: Optional[ExecutionContext] = None


class GoalUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[int] = None
    status: Optional[GoalStatus] = None


class GoalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    description: Optional[str]
    status: str
    priority: int
    context_json: Optional[dict]
    result_json: Optional[dict]
    created_at: datetime
    updated_at: datetime


class GoalStepResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    goal_id: uuid.UUID
    step_number: int
    adapter_name: str
    status: str
    input_json: Optional[dict]
    output_json: Optional[dict]
    error_message: Optional[str]
    created_at: datetime
