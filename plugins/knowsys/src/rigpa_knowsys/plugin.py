"""KnowsysPlugin — vault-first notes, PARA folders, three-vector retrieval.

Satisfies the runtime-checkable ``RigpaPlugin`` Protocol from
``rigpa.core.plugins`` (ADR-001, ADR-009).

Slice status:

- Slice 2.1 shipped the Protocol-conformant scaffold.
- Slice 2.2 ported ORM models from Gnosis-KB (namespace stripped).
- Slice 2.3 lands the squashed initial migration ``knowsys_a001_initial.py``
  under :attr:`migrations_path` (pgvector extension, HNSW/GIN indexes,
  10 tables per Phase 2 §5).
- Slices 2.4–2.11 wire vault ingest, three-vector retrieval, FSRS review,
  PARA seeding, and the Knowsys MCP server.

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

        Slice 2.1 performs no I/O — routers, MCP server, and event
        subscribers are wired in later slices.
        """
        self._started = True
        log.info("plugin_startup", plugin=self.name, version=self.version)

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
