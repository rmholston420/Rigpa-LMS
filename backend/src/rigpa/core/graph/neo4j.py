"""rigpa.core.graph.neo4j — Neo4j fallback adapter (ADR-017).

Group C — Slice 1.C2.

This is a deliberate stub. The Phase 1 contract is to *establish the seam*:
expose a class that satisfies :class:`~rigpa.core.graph.protocol.GraphClient`
when imported, but raise a clear error if used at runtime. Full wiring (driver
acquisition, async session adapter, retry policy) lands in a later phase or
when the host environment selects ``RIGPA_GRAPH_BACKEND=neo4j``.

Implementation note
-------------------
The kernel already has ``rigpa.core.neo4j`` (the legacy async driver
singleton). When this stub is upgraded to a full adapter it will compose that
singleton rather than instantiate a second driver.
"""

from __future__ import annotations

from typing import Any

__all__ = ["Neo4jGraphClient", "Neo4jBackendNotConfigured"]


class Neo4jBackendNotConfigured(RuntimeError):
    """Raised when the Neo4j adapter is used before its wiring lands."""


class Neo4jGraphClient:
    """Stub Neo4j :class:`~rigpa.core.graph.protocol.GraphClient` (ADR-017).

    Construction is cheap and side-effect-free. Any method call raises
    :class:`Neo4jBackendNotConfigured` until the adapter is filled in.
    """

    def __init__(self, uri: str | None = None, *, auth: tuple[str, str] | None = None) -> None:
        self._uri = uri
        self._auth = auth

    def _not_yet(self, method: str) -> None:
        raise Neo4jBackendNotConfigured(
            f"Neo4jGraphClient.{method} is a Phase 1 stub. "
            "Set RIGPA_GRAPH_BACKEND=kuzu, or implement this adapter."
        )

    def query_cypher(
        self,
        cypher: str,
        params: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        self._not_yet("query_cypher")
        return []  # unreachable — silences type-checker

    def add_node(self, label: str, props: dict[str, Any]) -> str:
        self._not_yet("add_node")
        return ""  # unreachable

    def add_edge(
        self,
        from_id: str,
        to_id: str,
        rel_type: str,
        props: dict[str, Any] | None = None,
    ) -> None:
        self._not_yet("add_edge")

    def is_healthy(self) -> bool:
        return False  # never healthy until wired

    def close(self) -> None:
        return None
