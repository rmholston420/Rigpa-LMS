"""Local ``GraphClient`` Protocol for Knowsys (ADR-017 mirror).

The kernel already ships :class:`rigpa.core.graph.GraphClient`; Knowsys
re-declares a **structurally equivalent** Protocol here so:

* Knowsys can bind a graph client via FastAPI ``Depends`` without importing
  a concrete backend (KuzuDB / Neo4j) at plugin import time.
* The plugin-contract test walker (see
  :mod:`tests.test_plugin_contract.test_no_direct_embedding_model_import`)
  is unchanged — the graph Protocol is not on that forbidden list, but
  keeping the type import local means adding new adapters in later phases
  will not require touching Knowsys.

Slice 2.6 ships a :class:`NoopGraphClient` that satisfies the Protocol and
records emitted edges in memory. The real KuzuDB wiring lands with the
plugin loader work in Phase 1/2 seams — until then, tests inject the noop
via ``dependency_overrides`` and the router falls back to Postgres for
backlink reads.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

__all__ = ["GraphClient", "NoopGraphClient"]


@runtime_checkable
class GraphClient(Protocol):
    """Cypher-shaped graph interface (ADR-017).

    Structurally equivalent to :class:`rigpa.core.graph.GraphClient` — any
    kernel adapter (KuzuDB, Neo4j) satisfies this Protocol by duck typing.
    """

    def query_cypher(
        self,
        cypher: str,
        params: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Execute a Cypher query and return result rows as plain dicts."""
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


class NoopGraphClient:
    """In-memory graph client that records nodes and edges without persisting.

    Used as the Slice 2.6 default so the wikilink pipeline can run in tests
    and in production before Phase 1/2 wires a real KuzuDB adapter into the
    plugin loader. Emitted state is kept for test assertions.
    """

    def __init__(self) -> None:
        self.nodes: list[tuple[str, dict[str, Any]]] = []
        self.edges: list[tuple[str, str, str, dict[str, Any]]] = []

    def query_cypher(
        self,
        cypher: str,
        params: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        # Noop: return an empty result set; the Postgres ``notes_links``
        # table is the authoritative store for Slice 2.6 backlink reads.
        _ = (cypher, params)
        return []

    def add_node(self, label: str, props: dict[str, Any]) -> str:
        self.nodes.append((label, dict(props)))
        # Return a deterministic id derived from the id prop when available.
        node_id = str(props.get("id", f"noop-{len(self.nodes)}"))
        return node_id

    def add_edge(
        self,
        from_id: str,
        to_id: str,
        rel_type: str,
        props: dict[str, Any] | None = None,
    ) -> None:
        self.edges.append((from_id, to_id, rel_type, dict(props or {})))

    def is_healthy(self) -> bool:
        return True
