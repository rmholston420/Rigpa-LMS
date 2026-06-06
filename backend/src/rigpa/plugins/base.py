"""RigpaPlugin ABC — §4.2."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastapi import FastAPI
    from fastapi import APIRouter


class RigpaPlugin(ABC):
    """Abstract base class for all Rigpa plugins.

    Every plugin must:
    - Declare a unique ``name`` and ``version``.
    - Implement ``setup(app)`` called once on startup.
    - Implement ``teardown()`` called once on shutdown.

    Optionally, a plugin may expose:
    - ``get_router()`` returning an APIRouter to be mounted on the FastAPI app.
    - ``health_check()`` returning a dict consumed by the /health endpoint.
    """

    # ------------------------------------------------------------------
    # Identity — must be implemented by every plugin
    # ------------------------------------------------------------------

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique, slug-style name, e.g. 'neurolink'."""
        ...

    @property
    @abstractmethod
    def version(self) -> str:
        """SemVer string, e.g. '1.0.0'."""
        ...

    # ------------------------------------------------------------------
    # Lifecycle — must be implemented by every plugin
    # ------------------------------------------------------------------

    @abstractmethod
    async def setup(self, app: "FastAPI") -> None:
        """Called once during application startup (inside lifespan context).

        Use this hook to:
        - Start background tasks (e.g. EEGPump).
        - Connect to external services.
        - Store plugin state on ``app.state``.
        - Mount sub-applications if needed.
        """
        ...

    @abstractmethod
    async def teardown(self) -> None:
        """Called once during application shutdown (inside lifespan context).

        Use this hook to:
        - Stop background tasks.
        - Disconnect from external services.
        - Release all acquired resources.
        """
        ...

    # ------------------------------------------------------------------
    # Optional extensions
    # ------------------------------------------------------------------

    def get_router(self) -> "APIRouter | None":
        """Return an APIRouter to be included in the main FastAPI app.

        The router is mounted during ``setup()``.  If the plugin does not
        expose HTTP endpoints, return ``None`` (the default).
        """
        return None

    async def health_check(self) -> dict:
        """Return a health status dict for inclusion in ``GET /health``.

        Example::

            {"status": "ok", "hardware_connected": True}

        Override this method to surface plugin-specific health information.
        The default implementation returns a minimal ``{"status": "ok"}``.
        """
        return {"status": "ok"}

    # ------------------------------------------------------------------
    # Dunder helpers
    # ------------------------------------------------------------------

    def __repr__(self) -> str:
        return f"<RigpaPlugin name={self.name!r} version={self.version!r}>"
