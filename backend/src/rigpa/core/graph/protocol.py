"""rigpa.core.graph.protocol — Graph store Protocol (ADR-017).

The kernel does not depend on any single graph implementation; any object that
satisfies :class:`GraphClient` at runtime is acceptable.

The methods on this Protocol are deliberately Cypher-shaped because KuzuDB and
Neo4j both speak Cypher and Cypher is the lingua franca of GUTOE's URN
resolver (Group H).
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

__all__ = ["GraphClient"]


@runtime_checkable
class GraphClient(Protocol):
    """Pluggable graph-store abstraction.

    Implementations MUST be safe to use from a single thread / async task.
    Concurrent access is the caller's responsibility (typically a per-request
    handle obtained from a connection pool).
    """

    def query_cypher(
        self,
        cypher: str,
        params: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Execute a Cypher query and return the result rows as plain dicts."""
        ...

    def add_node(self, label: str, props: dict[str, Any]) -> str:
        """Create a node with ``label`` and ``props``; return its id."""
        ...

    def add_edge(
        self,
        from_id: str,
        to_id: str,
        rel_type: str,
        props: dict[str, Any] | None = None,
    ) -> None:
        """Create an edge ``(from_id)-[:rel_type {props}]->(to_id)``."""
        ...

    def is_healthy(self) -> bool:
        """Cheap readiness probe; True iff the store is reachable."""
        ...

    def close(self) -> None:
        """Release any resources held by this client."""
        ...
