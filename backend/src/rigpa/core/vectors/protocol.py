"""Pluggable vector storage Protocol (ADR-036).

The kernel never imports a concrete vector store. It binds to this Protocol
and is wired to an implementation at composition time. This lets us start on
pgvector for Phase 1 (ADR-019) and migrate to Qdrant (ADR-036) past the
5M-vector threshold without touching consumers.

All methods are async. Implementations MUST be safe to call concurrently
from a single asyncio event loop; cross-event-loop sharing is undefined.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class VectorStore(Protocol):
    """Pluggable vector storage abstraction (ADR-036).

    Implementations adapt this Protocol to a concrete backend (pgvector,
    Qdrant, Weaviate, etc.). The kernel and plugins consume this Protocol
    only \u2014 they never depend on backend-specific symbols.
    """

    async def upsert(
        self,
        collection: str,
        id: str,
        vector: list[float],
        payload: dict[str, Any],
    ) -> None:
        """Insert or replace a single ``(id, vector, payload)`` row.

        ``collection`` is a logical namespace (table name in pgvector,
        collection name in Qdrant). Implementations SHOULD create the
        collection lazily if it does not exist.
        """
        ...

    async def search(
        self,
        collection: str,
        query_vector: list[float],
        limit: int = 10,
        filter: dict[str, Any] | None = None,  # noqa: A002 - matches Qdrant API
    ) -> list[dict[str, Any]]:
        """Approximate-nearest-neighbour search.

        Returns up to ``limit`` rows, each with at least ``id``, ``score``,
        and ``payload`` keys. ``filter`` is a backend-agnostic key/value
        equality filter; implementations MAY support richer filter
        languages but must accept this minimal form.
        """
        ...

    async def delete(self, collection: str, id: str) -> None:
        """Remove a single row by id. No-op if the id does not exist."""
        ...

    async def is_healthy(self) -> bool:
        """Liveness probe. Return True iff the backend is reachable AND
        the configured collection(s) are queryable.
        """
        ...
