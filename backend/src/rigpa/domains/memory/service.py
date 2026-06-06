"""
rigpa.domains.memory.service — thin service layer over MemoryBridge.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from rigpa.domains.memory.bridge import MemoryBridge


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
