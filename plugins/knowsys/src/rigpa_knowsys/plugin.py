"""KnowsysPlugin — vault-first notes, PARA folders, three-vector retrieval.

Satisfies the runtime-checkable ``RigpaPlugin`` Protocol from
``rigpa.core.plugins`` (ADR-001, ADR-009).

Slice status:

- Slice 2.1 shipped the Protocol-conformant scaffold.
- Slice 2.2 ported ORM models from Gnosis-KB (namespace stripped).
- Slice 2.3 lands the squashed initial migration ``knowsys_a001_initial.py``
  under :attr:`migrations_path` (pgvector extension, HNSW/GIN indexes,
  10 tables per Phase 2 §5).
- Slice 2.4 mounts ``POST /api/v1/knowsys/ingest/upload`` and the
  supporting ``ingest_service`` state machine (QUEUED → PARSING → OCR →
  VIRUS_SCAN → WRITING → COMPLETED | FAILED) plus SHA-256 dedup.
- Slice 2.5 mounts ``POST /api/v1/knowsys/search`` (dense pgvector +
  sparse tsvector + RRF fusion + ColBERT MAX_SIM rerank). The concrete
  :class:`EmbeddingService` implementation lands with gnosis in Phase 4;
  until then callers see 503 unless the dependency is overridden.
- Slice 2.6 mounts ``GET /api/v1/knowsys/graph/{note_id}/backlinks`` and
  ships the wikilink extractor + backlink graph service. The KuzuDB
  wiring stays behind a :class:`GraphClient` Protocol — Slice 2.6 uses
  the in-memory :class:`NoopGraphClient` default; Phase 1/2 plugin-loader
  work will bind a real KuzuDB adapter.
- Slice 2.7 mounts ``POST /api/v1/knowsys/export`` and
  ``POST /api/v1/knowsys/import`` — JCS-canonicalised, Ed25519-signed
  vault export envelopes (ADR-006/006a). Signing key is injected via a
  FastAPI ``Depends`` seam so tests can supply an ephemeral keypair.
- Slices 2.8–2.11 wire the FSRS review, PARA seeding, and the Knowsys
  MCP server.

Dependency contract (ADR-009):

- ``requires = ("apex",)`` — Knowsys consumes ``apex.intention.updated``
  events (Slice 2.12) so Apex must be present in the plugin graph.
- ``provides = ("notes", "vector_search")`` — other plugins declare
  ``requires=("notes",)`` or ``("vector_search",)`` when they need
  Knowsys's read side.
- ``kernel_compat = ">=0.5,<1.0"`` — Knowsys targets the v0.5 kernel API
  frozen at Phase 1 tag ``v0.1-phase-1``.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import structlog

if TYPE_CHECKING:
    from fastapi import FastAPI

log = structlog.get_logger(__name__)


class KnowsysPlugin:
    """Knowsys plugin — Protocol-conformant scaffold implementation.

    Attributes are declared as class-level defaults so ``isinstance(instance,
    RigpaPlugin)`` succeeds without ``__init__`` boilerplate on the caller.
    Downstream slices override behaviour but must preserve these attributes.
    """

    # --- required by RigpaPlugin (ADR-001, ADR-009) -----------------------
    name: str = "knowsys"
    version: str = "0.1.0"
    requires: tuple[str, ...] = ("apex",)
    provides: tuple[str, ...] = ("notes", "vector_search")
    kernel_compat: str = ">=0.5,<1.0"

    # --- optional HasMigrations (ADR-022) ---------------------------------
    #
    # ``versions/`` holds ``knowsys_a001_initial.py`` as of Slice 2.3.
    # The kernel plugin loader discovers this directory via the
    # ``HasMigrations`` runtime-checkable Protocol.
    migrations_path: Path = Path(__file__).resolve().parents[2] / "migrations"

    def __init__(self: KnowsysPlugin) -> None:
        self._started: bool = False

    # ------------------------------------------------------------------
    # Required lifecycle
    # ------------------------------------------------------------------

    async def startup(self: KnowsysPlugin, app: FastAPI) -> None:
        """Initialise plugin resources; mount routers on ``app``.

        Slice 2.4 wires the ingest router at ``/api/v1/knowsys``. Router
        registration is scoped inside :meth:`startup` so importing this
        module does not pull FastAPI into environments that only need the
        ORM models (e.g. the standalone Alembic env).
        """
        # Local import to keep FastAPI a runtime-only dependency of the
        # plugin (ADR-001: plugins avoid import-time framework coupling
        # so their models can be loaded from tooling like Alembic without
        # dragging in the web server).
        from rigpa_knowsys.routers.export import router as export_router
        from rigpa_knowsys.routers.graph import router as graph_router
        from rigpa_knowsys.routers.ingest import router as ingest_router
        from rigpa_knowsys.routers.search import router as search_router

        app.include_router(ingest_router, prefix="/api/v1/knowsys")
        app.include_router(search_router, prefix="/api/v1/knowsys")
        app.include_router(graph_router, prefix="/api/v1/knowsys")
        app.include_router(export_router, prefix="/api/v1/knowsys")

        self._started = True
        log.info(
            "plugin_startup",
            plugin=self.name,
            version=self.version,
            routers_mounted=["ingest", "search", "graph", "export"],
        )

    async def shutdown(self: KnowsysPlugin) -> None:
        """Release resources acquired in :py:meth:`startup`."""
        self._started = False
        log.info("plugin_shutdown", plugin=self.name)

    async def health_check(self: KnowsysPlugin) -> dict[str, Any]:
        """Return the plugin health payload.

        Slice 2.1 budget: return within 500 ms without touching I/O.
        Later slices include downstream dependency status (Postgres,
        pgvector, KuzuDB, MCP server) while staying inside the budget.
        """
        return {
            "status": "ok" if self._started else "degraded",
            "name": self.name,
            "version": self.version,
        }
