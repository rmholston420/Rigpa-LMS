"""
rigpa.domains.memory.schemas — Pydantic v2 models for memory domain.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class MemoryStoreRequest(BaseModel):
    content: str
    metadata: Optional[Dict[str, Any]] = None


class MemoryStoreResponse(BaseModel):
    memory_id: str


class MemoryQueryRequest(BaseModel):
    query: str
    limit: int = 10


class MemoryQueryResponse(BaseModel):
    results: List[Dict[str, Any]]


class MemoryLinkRequest(BaseModel):
    source_id: str
    target_id: str
    relationship: str = "RELATED_TO"


class MemoryGraphResponse(BaseModel):
    nodes: List[Dict[str, Any]]
    relationships: List[Dict[str, Any]]
