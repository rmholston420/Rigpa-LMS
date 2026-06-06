"""
rigpa.domains.agents.schemas — Pydantic v2 models.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict


class AgentCreate(BaseModel):
    name: str
    description: Optional[str] = None
    capabilities: Optional[List[str]] = None
    config_json: Optional[Dict[str, Any]] = None


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: Optional[str]
    capabilities: Optional[List[str]]
    config_json: Optional[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime


class AgentRunRequest(BaseModel):
    input_json: Optional[Dict[str, Any]] = None
    goal_id: Optional[str] = None


class AgentRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    agent_id: str
    status: str
    input_json: Optional[Dict[str, Any]]
    output_json: Optional[Dict[str, Any]]
    goal_id: Optional[str]
    created_at: datetime
    updated_at: datetime
