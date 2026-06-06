"""Plugin registry — §4.2."""
from __future__ import annotations

from rigpa.plugins.base import RigpaPlugin


class PluginRegistry:
    """In-memory registry of loaded Rigpa plugins.

    Plugins are keyed by their ``name`` property.  Attempting to register
    two plugins with the same name raises :exc:`ValueError`.
    """

    def __init__(self) -> None:
        self._plugins: dict[str, RigpaPlugin] = {}

    # ------------------------------------------------------------------
    # Mutators
    # ------------------------------------------------------------------

    def register(self, plugin: RigpaPlugin) -> None:
        """Register *plugin*.  Raises :exc:`ValueError` on duplicate names."""
        if plugin.name in self._plugins:
            raise ValueError(
                f"Plugin '{plugin.name}' is already registered. "
                "Each plugin name must be unique."
            )
        self._plugins[plugin.name] = plugin

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------

    def get(self, name: str) -> RigpaPlugin | None:
        """Return the plugin registered under *name*, or ``None``."""
        return self._plugins.get(name)

    def all(self) -> list[RigpaPlugin]:
        """Return all registered plugins as a list."""
        return list(self._plugins.values())

    def names(self) -> list[str]:
        """Return the names of all registered plugins."""
        return list(self._plugins.keys())

    def __len__(self) -> int:
        return len(self._plugins)

    def __contains__(self, name: str) -> bool:
        return name in self._plugins

    def __repr__(self) -> str:
        return f"<PluginRegistry plugins={self.names()!r}>"
