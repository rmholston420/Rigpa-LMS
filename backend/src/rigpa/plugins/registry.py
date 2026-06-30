"""Plugin registry wrapper — strict uniqueness on top of the Protocol contract.

The canonical Protocol and a permissive registry live in
:mod:`rigpa.core.plugins`. This module re-exports :class:`RigpaPlugin` and
provides :class:`PluginRegistry`, a subclass that **raises** :class:`ValueError`
on duplicate names — preserving the semantics callers in :mod:`rigpa.main` and
:mod:`rigpa.core.health` depend on.

ADR-001: single Protocol contract for all plugins (no ABC).
"""

from __future__ import annotations

from rigpa.core.plugins import PluginRegistry as _CorePluginRegistry
from rigpa.core.plugins import RigpaPlugin

__all__ = ["PluginRegistry", "RigpaPlugin"]


class PluginRegistry(_CorePluginRegistry):
    """In-memory registry of loaded Rigpa plugins (duplicate names raise)."""

    def register(self, plugin: RigpaPlugin) -> None:
        """Register a plugin instance.

        Raises
        ------
        ValueError
            If a plugin with the same :attr:`~RigpaPlugin.name` has already
            been registered.
        """
        if plugin.name in self._plugins:
            raise ValueError(
                f"Plugin '{plugin.name}' is already registered. " "Plugin names must be unique."
            )
        super().register(plugin)
