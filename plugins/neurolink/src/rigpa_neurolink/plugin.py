"""NeurolinkPlugin — declares the rigpa.plugins entry point."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fastapi import FastAPI

logger = logging.getLogger(__name__)


class NeurolinkPlugin:
    """Rigpa plugin contract implementation for the neurolink package.

    Entry point declared in pyproject.toml::

        [project.entry-points."rigpa.plugins"]
        neurolink = "rigpa_neurolink.plugin:NeurolinkPlugin"
    """

    name = "neurolink"
    version = "0.1.0"

    def __init__(self) -> None:
        self._healthy = False

    # ------------------------------------------------------------------
    # Plugin lifecycle
    # ------------------------------------------------------------------

    async def startup(self, app: FastAPI) -> None:
        """Called by the plugin loader during app startup."""
        from rigpa_neurolink.router import router
        app.include_router(router)
        self._healthy = True
        logger.info("NeurolinkPlugin started")

    async def shutdown(self) -> None:
        """Called by the plugin loader during app shutdown."""
        self._healthy = False
        logger.info("NeurolinkPlugin stopped")

    # ------------------------------------------------------------------
    # Health contribution
    # ------------------------------------------------------------------

    async def health(self) -> dict[str, Any]:
        """Contribute to the /health endpoint."""
        return {"neurolink": {"status": "ok" if self._healthy else "degraded", "version": self.version}}
