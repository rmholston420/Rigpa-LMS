"""GnosisPlugin — Protocol-conformant embedding-service plugin scaffold.

Satisfies the runtime-checkable ``RigpaPlugin`` Protocol from
``rigpa.core.plugins`` (ADR-001, ADR-009). Slice 4.1 delivers the
scaffold; Slice 4.2 wires the concrete ``LocalEmbeddingService``
(dense ``bge-base-en-v1.5`` + ColBERT-v2 token embeddings) behind the
``EmbeddingService`` Protocol frozen in PR #11.

Design notes (see ``docs/Rigpa-LMS-Integration-Plan.md``, Phase 4):

- ``requires=()`` — Gnosis has no plugin-loader dependency on Knowsys.
  Knowsys reaches Gnosis's concrete service through the frozen
  ``EmbeddingService`` Protocol seam, not a plugin edge (which would
  cycle at boot).
- ``provides=("embedding",)`` — capability tag mirroring the Protocol
  surface. The kernel plugin registry uses this so consumers can look
  up an embedding provider generically.
- ``kernel_compat=">=0.5,<1.0"`` — matches Knowsys (Phase 2).
- ``startup``/``shutdown`` are intentionally no-ops in Slice 4.1 so the
  Slice 2.1 500 ms ``health_check`` budget is easily met without I/O.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import structlog

if TYPE_CHECKING:
    from fastapi import FastAPI

log = structlog.get_logger(__name__)


class GnosisPlugin:
    """Minimal ``RigpaPlugin`` Protocol implementation for the Gnosis plugin.

    Attributes are declared as class-level defaults so ``isinstance(instance,
    RigpaPlugin)`` succeeds without requiring subclass-side ``__init__``
    boilerplate. Slice 4.2 will override ``startup`` to construct and
    register the concrete ``EmbeddingService``.
    """

    # --- required by RigpaPlugin (ADR-001, ADR-009) -----------------------
    name: str = "gnosis"
    version: str = "0.1.0"
    requires: tuple[str, ...] = ()
    provides: tuple[str, ...] = ("embedding",)
    kernel_compat: str = ">=0.5,<1.0"

    # --- optional HasMigrations (ADR-022) ---------------------------------
    migrations_path: Path = Path(__file__).resolve().parents[2] / "migrations"

    def __init__(self: GnosisPlugin) -> None:
        self._started: bool = False

    # ------------------------------------------------------------------
    # Required lifecycle
    # ------------------------------------------------------------------

    async def startup(self: GnosisPlugin, app: FastAPI) -> None:
        """Initialise plugin resources; mount routers on ``app``.

        Slice 4.1 performs no I/O. Slice 4.2 will construct the
        ``LocalEmbeddingService`` (lazy-loaded, gated by
        ``PHASE_4_LIVE_MODEL=1``) and register it under the
        ``embedding`` capability so Knowsys can resolve it via the
        frozen Protocol.
        """
        self._started = True
        log.info("plugin_startup", plugin=self.name, version=self.version)

    async def shutdown(self: GnosisPlugin) -> None:
        """Release resources acquired in :py:meth:`startup`.

        Slice 4.1 has nothing to release. Slice 4.2 will drop model
        handles here if any were materialised.
        """
        self._started = False
        log.info("plugin_shutdown", plugin=self.name)

    async def health_check(self: GnosisPlugin) -> dict[str, Any]:
        """Return the plugin health payload under the 500 ms budget.

        Slice 4.2 will extend this with per-model readiness signals
        (e.g. ``dense_model_loaded``, ``colbert_model_loaded``) while
        keeping the response synchronous and I/O-free unless the live
        model gate is enabled.
        """
        return {
            "status": "ok" if self._started else "degraded",
            "name": self.name,
            "version": self.version,
        }
