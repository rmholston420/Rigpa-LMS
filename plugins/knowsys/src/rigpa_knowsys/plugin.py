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
- Slices 2.8–2.10 wire the FSRS review, kernel frontend shell, and the
  PARA folder seed.
- Slice 2.11 wires the ``fastapi-mcp`` server via the ``HasMCPServer``
  optional Protocol (ADR-011a / ADR-027). ``get_mcp_server()`` returns
  the FastAPI application built by
  :func:`mcp_servers.knowsys.server.build_knowsys_mcp_app`; the plugin
  caches the instance so the aggregating proxy and the stand-alone
  uvicorn process share the same app object.
- Slice 2.12 subscribes to ``apex.intention.updated`` to close the LMS loop.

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
    from collections.abc import Awaitable, Callable

    from fastapi import FastAPI
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    EventHandler = Callable[[str, Any], Awaitable[None]]
    AsyncSessionFactory = async_sessionmaker[AsyncSession]

log = structlog.get_logger(__name__)

# Default port for the stand-alone Knowsys MCP server (ADR-027, spec §2.11).
# Not bound at import time; the plugin only records the assignment so an
# operator running ``uvicorn mcp_servers.knowsys.server:app --port ...``
# has a single source of truth for the canonical port.
KNOWSYS_MCP_PORT: int = 8011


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
        # Lazy MCP-app cache. Populated on first ``get_mcp_server()``
        # call so importing this module (e.g. from Alembic env) never
        # constructs a FastAPI app and never touches the token service.
        self._mcp_app: FastAPI | None = None
        # Event-handler cache (Slice 2.12 — ``HasEventHandlers``
        # optional Protocol). Populated on first ``get_event_handlers``
        # call so a fresh instance can be introspected without eagerly
        # binding to a session factory. ``startup`` re-uses the cache
        # so subscribe/unsubscribe pair on identical callable identity.
        self._event_handlers: dict[str, EventHandler] | None = None
        # The ``async_sessionmaker`` bound at ``startup``. Kept so tests
        # can inject an in-memory sessionmaker before ``startup()`` runs.
        self._session_factory: AsyncSessionFactory | None = None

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
        from rigpa_knowsys.routers.notes import router as notes_router
        from rigpa_knowsys.routers.graph import router as graph_router
        from rigpa_knowsys.routers.ingest import router as ingest_router
        from rigpa_knowsys.routers.search import router as search_router

        app.include_router(ingest_router, prefix="/api/v1/knowsys")
        app.include_router(search_router, prefix="/api/v1/knowsys")
        app.include_router(graph_router, prefix="/api/v1/knowsys")
        app.include_router(export_router, prefix="/api/v1/knowsys")
        app.include_router(notes_router, prefix="/api/v1/knowsys")

        # --- Slice 2.12: wire the LMS-loop event handler ---------------
        # Tests inject ``self._session_factory`` before calling startup;
        # in production we resolve it from the kernel database module.
        if self._session_factory is None:
            from rigpa.core.database import get_session_factory

            self._session_factory = get_session_factory()

        from rigpa.core.events import get_event_bus

        handlers = self.get_event_handlers()
        bus = get_event_bus()
        for event_type, handler in handlers.items():
            bus.subscribe(event_type, handler)  # type: ignore[arg-type]

        self._started = True
        log.info(
            "plugin_startup",
            plugin=self.name,
            version=self.version,
            routers_mounted=["ingest", "search", "graph", "export"],
            event_handlers_subscribed=sorted(handlers.keys()),
        )

    async def shutdown(self: KnowsysPlugin) -> None:
        """Release resources acquired in :py:meth:`startup`.

        Unsubscribes the Slice 2.12 event handlers so a subsequent
        ``startup`` does not stack duplicate subscriptions on the
        shared kernel bus.
        """
        if self._event_handlers is not None:
            from rigpa.core.events import get_event_bus

            bus = get_event_bus()
            for event_type, handler in self._event_handlers.items():
                bus.unsubscribe(event_type, handler)  # type: ignore[arg-type]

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
            "mcp_server_ready": self._mcp_app is not None,
        }

    # ------------------------------------------------------------------
    # Optional HasMCPServer (ADR-011a / ADR-027 — Slice 2.11)
    # ------------------------------------------------------------------

    def get_mcp_server(self: KnowsysPlugin) -> object:
        """Return the FastAPI app hosting the Knowsys MCP tool routes.

        Cached after the first call so the aggregating proxy
        (:mod:`rigpa.mcp_proxy`) and any in-process caller share one app
        instance — critical because FastAPI's ``dependency_overrides``
        dict is per-app, and diverging instances would silently ignore
        overrides applied to the "other" copy.

        Return type is ``object`` (not ``FastAPI``) to match the
        ``HasMCPServer`` Protocol signature; the concrete type is
        :class:`fastapi.FastAPI` and callers may cast as needed.
        """
        if self._mcp_app is None:
            # Local import: keeps ``fastapi`` and the tools module off
            # the plugin's import graph for tooling (Alembic env, model
            # discovery) that only needs the ORM.
            from mcp_servers.knowsys.server import build_knowsys_mcp_app

            self._mcp_app = build_knowsys_mcp_app()
            log.info(
                "knowsys_mcp_server_built",
                port=KNOWSYS_MCP_PORT,
                tools=[
                    "search_notes",
                    "create_note",
                    "get_review_queue",
                    "list_tags",
                ],
            )
        return self._mcp_app

    # ------------------------------------------------------------------
    # Optional HasEventHandlers (Slice 2.12 — LMS loop, ADR-045)
    # ------------------------------------------------------------------

    def get_event_handlers(self: KnowsysPlugin) -> dict[str, object]:
        """Return the ``event_type → handler`` mapping for Knowsys.

        Satisfies the ``HasEventHandlers`` optional Protocol. The mapping
        is cached so ``startup``/``shutdown`` subscribe and unsubscribe
        against **identical** callable identity — required because the
        kernel bus removes handlers by ``list.remove`` (identity match).

        Return type is ``dict[str, object]`` to match the Protocol
        signature; the concrete value type is
        ``Callable[[str, Any], Awaitable[None]]``.
        """
        if self._event_handlers is None:
            if self._session_factory is None:
                from rigpa.core.database import get_session_factory

                self._session_factory = get_session_factory()

            from rigpa_knowsys.event_handlers import build_event_handlers

            self._event_handlers = build_event_handlers(self._session_factory)
        # Return a shallow copy so external callers cannot mutate the
        # cache and break subscribe/unsubscribe identity.
        return dict(self._event_handlers)
