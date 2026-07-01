"""ScaffoldPlugin — canonical Protocol-conformant plugin scaffold.

Satisfies the runtime-checkable ``RigpaPlugin`` Protocol from
``rigpa.core.plugins`` (ADR-001, ADR-009).

When you fork this scaffold:

1. Rename this file's ``ScaffoldPlugin`` → ``<Name>Plugin``.
2. Set ``name``, ``requires``, ``provides``, ``kernel_compat``.
3. Register the entry point in ``pyproject.toml``::

       [project.entry-points."rigpa.plugins"]
       <name> = "rigpa_<name>.plugin:<Name>Plugin"

4. Mount routers, start MCP servers, and subscribe to events inside
   :py:meth:`startup`. Release the same resources in :py:meth:`shutdown`.

The scaffold's ``startup``/``shutdown`` are intentionally no-ops. Health
returns ``ok`` immediately so the contract test can measure a sub-500 ms
budget without touching I/O.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import structlog

if TYPE_CHECKING:
    from fastapi import FastAPI

log = structlog.get_logger(__name__)


class ScaffoldPlugin:
    """Minimal ``RigpaPlugin`` Protocol implementation used as a scaffold.

    Attributes are declared as class-level defaults so ``isinstance(instance,
    RigpaPlugin)`` succeeds without requiring subclass-side ``__init__``
    boilerplate. Fork-and-override for real plugins.
    """

    # --- required by RigpaPlugin (ADR-001, ADR-009) -----------------------
    name: str = "scaffold"
    version: str = "0.1.0"
    requires: tuple[str, ...] = ()
    provides: tuple[str, ...] = ()
    kernel_compat: str = ">=0.1,<1.0"

    # --- optional HasMigrations (ADR-022) ---------------------------------
    migrations_path: Path = Path(__file__).resolve().parents[2] / "migrations"

    def __init__(self: ScaffoldPlugin) -> None:
        self._started: bool = False

    # ------------------------------------------------------------------
    # Required lifecycle
    # ------------------------------------------------------------------

    async def startup(self: ScaffoldPlugin, app: FastAPI) -> None:
        """Initialise plugin resources; mount routers on ``app``.

        The scaffold performs no I/O — real plugins mount their router here,
        e.g. ``app.include_router(self.get_router())``.
        """
        self._started = True
        log.info("plugin_startup", plugin=self.name, version=self.version)

    async def shutdown(self: ScaffoldPlugin) -> None:
        """Release resources acquired in :py:meth:`startup`."""
        self._started = False
        log.info("plugin_shutdown", plugin=self.name)

    async def health_check(self: ScaffoldPlugin) -> dict[str, Any]:
        """Return the plugin health payload.

        Real plugins should include downstream dependency status here
        (DB, event bus, MCP server) and stay under the 500 ms Slice-2.1
        contract budget.
        """
        return {
            "status": "ok" if self._started else "degraded",
            "name": self.name,
            "version": self.version,
        }
