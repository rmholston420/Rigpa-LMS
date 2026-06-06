"""Neurolink RigpaPlugin implementation."""
from __future__ import annotations

from typing import Optional

from fastapi import FastAPI


class NeurolinkPlugin:
    """Neurolink plugin — registers EEG calibration and session routes.

    Implements the RigpaPlugin ABC contract from rigpa.core.plugins.
    """

    name = "neurolink"
    version = "0.1.0"

    def register(self, app: FastAPI) -> None:
        from rigpa_neurolink.router import router
        app.include_router(router)

    async def health(self) -> dict[str, str]:
        return {"plugin": self.name, "status": "ok"}
