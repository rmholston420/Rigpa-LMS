"""
rigpa_lms.domains.memory.schemas — Pydantic v2 models for memory domain.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------

class MemoryCreate(BaseModel):
    content: str
    metadata: dict[str, Any] | None = None


class MemoryResponse(BaseModel):
    memory_id: str
    content: str | None = None
    metadata: dict[str, Any] | None = None


# Aliases for backwards compat with service layer
MemoryStoreRequest = MemoryCreate
MemoryStoreResponse = MemoryResponse


# ---------------------------------------------------------------------------
# Query
# ---------------------------------------------------------------------------

class MemoryQueryRequest(BaseModel):
    query: str
    limit: int = 10


class MemoryQueryResponse(BaseModel):
    results: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# Link
# ---------------------------------------------------------------------------

class MemoryLink(BaseModel):
    source_id: str
    target_id: str
    relationship: str = "RELATED_TO"


# Alias
MemoryLinkRequest = MemoryLink


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------

class MemoryGraph(BaseModel):
    nodes: list[dict[str, Any]]
    relationships: list[dict[str, Any]]


# Alias
MemoryGraphResponse = MemoryGraph
