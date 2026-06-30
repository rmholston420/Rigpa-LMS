"""Plugin ABC — §4.2.

All Rigpa plugins must subclass :class:`RigpaPlugin` and implement the
four abstract methods listed below.  The plugin loader calls ``setup()``
at startup and ``teardown()`` at graceful shutdown.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from fastapi import FastAPI


class RigpaPlugin(ABC):
    """Abstract base class for all Rigpa-v3 plugins.

    Concrete plugins are discovered by :func:`~rigpa_lms.plugins.loader.discover_plugins`
    via Python entry points in the ``rigpa_lms.plugins`` group.

    Minimum implementation required:

    .. code-block:: python

        class MyPlugin(RigpaPlugin):
            @property
            def name(self) -> str:   return "my_plugin"

            @property
            def version(self) -> str: return "1.0.0"

            async def setup(self, app: FastAPI) -> None: ...
            async def teardown(self) -> None: ...
    """

    # ------------------------------------------------------------------
    # Identity — abstract
    # ------------------------------------------------------------------

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique snake_case plugin identifier (e.g. ``"neurolink"``)."""
        ...

    @property
    @abstractmethod
    def version(self) -> str:
        """Semantic version string (e.g. ``"1.0.0"``)."""
        ...

    # ------------------------------------------------------------------
    # Lifecycle — abstract
    # ------------------------------------------------------------------

    @abstractmethod
    async def setup(self, app: FastAPI) -> None:
        """Initialise the plugin and register resources on *app*.

        Called once at application startup, after all core services are
        ready.  Use this method to:
        - Mount FastAPI routers
        - Start background tasks
        - Establish database connections
        - Register signal handlers

        Parameters
        ----------
        app:
            The main FastAPI application instance.
        """
        ...

    @abstractmethod
    async def teardown(self) -> None:
        """Release all resources held by the plugin.

        Called once at application shutdown (SIGTERM or ``CTRL+C``).
        Use this method to:
        - Cancel background tasks
        - Close database connections
        - Disconnect hardware
        """
        ...

    # ------------------------------------------------------------------
    # Optional hooks — override in subclasses as needed
    # ------------------------------------------------------------------

    def get_router(self) -> Optional[object]:
        """Return the plugin's FastAPI router, or ``None`` if not applicable.

        The core app calls this after :meth:`setup` to register the
        router in the OpenAPI schema.  If the router was already mounted
        inside :meth:`setup`, this can safely return ``None``.
        """
        return None

    async def health_check(self) -> dict:
        """Return a dict describing the plugin's health.

        The core ``/health`` endpoint aggregates results from all plugins.
        Default implementation returns ``{"status": "ok"}``.
        """
        return {"status": "ok"}

    def __repr__(self) -> str:
        return f"<{type(self).__name__} name={self.name!r} version={self.version!r}>"
