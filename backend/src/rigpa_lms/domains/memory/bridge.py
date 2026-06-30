"""
rigpa_lms.domains.memory.bridge — MemoryBridge: Neo4j Cypher operations.
"""
from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

import structlog

from rigpa_lms.core.neo4j import get_neo4j_driver

log = structlog.get_logger(__name__)


class MemoryBridge:
    """Thin async wrapper around Neo4j Cypher queries for memory storage."""

    async def store_memory(
        self,
        user_id: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Create a (:Memory) node. Returns the new node's UUID."""
        memory_id = str(uuid.uuid4())
        driver = get_neo4j_driver()
        async with driver.session() as session:
            await session.run(
                """
                MERGE (u:User {id: $user_id})
                CREATE (m:Memory {id: $memory_id, content: $content,
                                   user_id: $user_id, metadata: $metadata})
                CREATE (u)-[:HAS_MEMORY]->(m)
                """,
                user_id=user_id,
                memory_id=memory_id,
                content=content,
                metadata=str(metadata or {}),
            )
        log.info("memory_stored", memory_id=memory_id, user_id=user_id)
        return memory_id

    async def query_memories(
        self,
        user_id: str,
        query: str,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        """Keyword search over (:Memory) nodes for a user."""
        driver = get_neo4j_driver()
        # Use a distinct variable name to avoid shadowing the `query` parameter.
        async with driver.session() as neo_session:
            result = await neo_session.run(
                """
                MATCH (u:User {id: $user_id})-[:HAS_MEMORY]->(m:Memory)
                WHERE toLower(m.content) CONTAINS toLower($search_query)
                RETURN m.id AS id, m.content AS content, m.metadata AS metadata
                LIMIT $limit
                """,
                user_id=user_id,
                search_query=query,
                limit=limit,
            )
            records = await result.data()
        return records  # type: ignore[return-value]

    async def link_memories(
        self,
        source_id: str,
        target_id: str,
        relationship: str = "RELATED_TO",
    ) -> None:
        """Create a directed relationship between two Memory nodes."""
        driver = get_neo4j_driver()
        async with driver.session() as session:
            await session.run(
                f"""
                MATCH (a:Memory {{id: $source_id}})
                MATCH (b:Memory {{id: $target_id}})
                MERGE (a)-[:{relationship}]->(b)
                """,
                source_id=source_id,
                target_id=target_id,
            )

    async def get_memory_graph(
        self,
        user_id: str,
        depth: int = 2,
    ) -> Dict[str, Any]:
        """Return nodes and relationships for visualization."""
        driver = get_neo4j_driver()
        async with driver.session() as session:
            result = await session.run(
                f"""
                MATCH path = (u:User {{id: $user_id}})-[:HAS_MEMORY]->(m:Memory)
                -[*0..{depth}]->(:Memory)
                RETURN collect(DISTINCT m) AS nodes,
                       collect(DISTINCT relationships(path)) AS rels
                """,
                user_id=user_id,
            )
            record = await result.single()
        if record is None:
            return {"nodes": [], "relationships": []}
        return {
            "nodes": [dict(n) for n in (record["nodes"] or [])],
            "relationships": [
                {"type": str(r.type), "start": r.start_node.id, "end": r.end_node.id}
                for rel_list in (record["rels"] or [])
                for r in rel_list
            ],
        }

    async def delete_memory(self, memory_id: str) -> None:
        driver = get_neo4j_driver()
        async with driver.session() as session:
            await session.run(
                "MATCH (m:Memory {id: $memory_id}) DETACH DELETE m",
                memory_id=memory_id,
            )
