"""MagiPlugin — Protocol-conformant scaffold for the Magi council plugin.

Satisfies the runtime-checkable ``RigpaPlugin`` Protocol from
``rigpa.core.plugins`` (ADR-001, ADR-009).

Slice 5.1 ships the scaffold only. ``startup``/``shutdown`` are no-ops and
``health_check`` returns immediately so the contract test can measure a
sub-500 ms budget without touching I/O. The councillor roster seed loader,
council schema, resolution strategies, and orchestrator land in Slice 5.2+.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import structlog

if TYPE_CHECKING:
    from fastapi import FastAPI

log = structlog.get_logger(__name__)


class MagiPlugin:
    """``RigpaPlugin`` Protocol implementation for the Magi plugin.

    Attributes are declared as class-level defaults so ``isinstance(instance,
    RigpaPlugin)`` succeeds without requiring subclass-side ``__init__``
    boilerplate. Slice 5.2+ overrides ``startup`` to seed the councillor
    roster and wire the council orchestrator.
    """

    # --- required by RigpaPlugin (ADR-001, ADR-009) -----------------------
    name: str = "magi"
    version: str = "0.1.0"
    requires: tuple[str, ...] = ()
    provides: tuple[str, ...] = ()
    kernel_compat: str = ">=0.5,<1.0"

    # --- optional HasMigrations (ADR-022) ---------------------------------
    migrations_path: Path = Path(__file__).resolve().parents[2] / "migrations"

    def __init__(self: MagiPlugin) -> None:
        self._started: bool = False

    # ------------------------------------------------------------------
    # Required lifecycle
    # ------------------------------------------------------------------

    async def startup(self: MagiPlugin, app: FastAPI) -> None:
        """Initialise plugin resources; mount routers on ``app``.

        Slice 5.1 performs no I/O. Roster seed loader wired in Slice 5.2.
        ``app`` is accepted for Protocol conformance; no router is mounted
        in this slice.
        """
        del app  # Roster seed loader wired in Slice 5.2.
        self._started = True
        log.info("plugin_startup", plugin=self.name, version=self.version)

    async def shutdown(self: MagiPlugin) -> None:
        """Release resources acquired in :py:meth:`startup`."""
        self._started = False
        log.info("plugin_shutdown", plugin=self.name)

    async def health_check(self: MagiPlugin) -> dict[str, Any]:
        """Return the plugin health payload under the 500 ms budget.

        Slice 5.1's scaffold performs no I/O. Slice 5.2+ adds downstream
        dependency status (DB, event bus, councillor roster) here while
        staying under the 500 ms Slice-2.1 contract budget.
        """
        return {
            "status": "ok" if self._started else "degraded",
            "name": self.name,
            "version": self.version,
        }
