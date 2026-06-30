"""Plugin registry — §4.3.

The :class:`PluginRegistry` is a thin dict wrapper that maps plugin names
to :class:`~rigpa_lms.plugins.base.RigpaPlugin` instances.  It is populated
by :func:`~rigpa_lms.plugins.loader.discover_plugins` and is accessible at
``request.app.state.plugin_registry`` inside route handlers.
"""
from __future__ import annotations

from typing import Optional

from rigpa_lms.plugins.base import RigpaPlugin


class PluginRegistry:
    """In-memory registry of loaded Rigpa plugins.

    Raises :exc:`ValueError` if the same plugin name is registered twice.
    """

    def __init__(self) -> None:
        self._plugins: dict[str, RigpaPlugin] = {}

    def register(self, plugin: RigpaPlugin) -> None:
        """Register a plugin instance.

        Parameters
        ----------
        plugin:
            A :class:`~rigpa_lms.plugins.base.RigpaPlugin` instance.

        Raises
        ------
        ValueError
            If a plugin with the same :attr:`~RigpaPlugin.name` has
            already been registered.
        """
        if plugin.name in self._plugins:
            raise ValueError(
                f"Plugin '{plugin.name}' is already registered. "
                "Plugin names must be unique."
            )
        self._plugins[plugin.name] = plugin

    def get(self, name: str) -> Optional[RigpaPlugin]:
        """Return the plugin with the given name, or ``None``."""
        return self._plugins.get(name)

    def all(self) -> list[RigpaPlugin]:
        """Return all registered plugins as an ordered list."""
        return list(self._plugins.values())

    def names(self) -> list[str]:
        """Return all registered plugin names."""
        return list(self._plugins.keys())

    def __len__(self) -> int:
        return len(self._plugins)

    def __repr__(self) -> str:
        return f"<PluginRegistry plugins={self.names()!r}>"
