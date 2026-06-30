"""
rigpa_lms.domains.memory.service — thin service layer over MemoryBridge.

Exposes both:
  1. MemoryService class  (for callers that instantiate with MemoryService())
  2. Module-level async functions store / query / link / get_graph / delete
     (for the router which calls ``await service.store(user_id, payload)``)
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from rigpa_lms.domains.memory.bridge import MemoryBridge
from rigpa_lms.domains.memory.schemas import (
    MemoryCreate,
    MemoryGraph,
    MemoryLink,
    MemoryQueryResponse,
    MemoryResponse,
)

# ── Singleton bridge ────────────────────────────────────────────────────────────────
# The module creates one MemoryBridge instance so that routers calling
# `service.store(...)` and `service.query(...)` share the same connection.
_bridge = MemoryBridge()


# ── Module-level functions (used by the router) ──────────────────────────────

async def store(user_id: UUID, payload: MemoryCreate) -> MemoryResponse:
    """Store a memory and return its ID."""
    memory_id = await _bridge.store_memory(
        str(user_id),
        payload.content,
        payload.metadata,
    )
    return MemoryResponse(
        memory_id=memory_id,
        content=payload.content,
        metadata=payload.metadata,
    )


async def query(
    user_id: UUID, query_text: str, limit: int = 10
) -> List[Dict[str, Any]]:
    """Query memories and return raw result dicts."""
    return await _bridge.query_memories(str(user_id), query_text, limit)


async def link(user_id: UUID, payload: MemoryLink) -> None:
    """Create a directed relationship between two memories."""
    await _bridge.link_memories(
        payload.source_id,
        payload.target_id,
        payload.relationship,
    )


async def get_graph(user_id: UUID, depth: int = 2) -> MemoryGraph:
    """Return the memory graph as nodes + relationships."""
    raw = await _bridge.get_memory_graph(str(user_id), depth)
    return MemoryGraph(
        nodes=raw.get("nodes", []),
        relationships=raw.get("relationships", []),
    )


async def delete(user_id: UUID, memory_id: str) -> None:
    """Hard-delete a memory node."""
    await _bridge.delete_memory(memory_id)


# ── MemoryService class (kept for callers that use class instantiation) ───────

class MemoryService:
    def __init__(self) -> None:
        self._bridge = MemoryBridge()

    async def store_memory(
        self,
        user_id: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        return await self._bridge.store_memory(user_id, content, metadata)

    async def query_memories(
        self,
        user_id: str,
        query: str,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        return await self._bridge.query_memories(user_id, query, limit)

    async def link_memories(
        self,
        source_id: str,
        target_id: str,
        relationship: str = "RELATED_TO",
    ) -> None:
        await self._bridge.link_memories(source_id, target_id, relationship)

    async def get_memory_graph(
        self,
        user_id: str,
        depth: int = 2,
    ) -> Dict[str, Any]:
        return await self._bridge.get_memory_graph(user_id, depth)

    async def delete_memory(self, memory_id: str) -> None:
        await self._bridge.delete_memory(memory_id)
