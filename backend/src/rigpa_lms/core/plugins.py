"""
rigpa_lms.core.plugins
───────────────────
Plugin loader using Python entry points (importlib.metadata).

Plugin entry point group: ``rigpa_lms.plugins``

A plugin package registers itself in its own pyproject.toml::

    [project.entry-points."rigpa_lms.plugins"]
    neurolink = "rigpa_neurolink:NeuroLinkPlugin"

Each plugin class must implement the RigpaPlugin protocol.
"""
from __future__ import annotations

from importlib.metadata import entry_points
from typing import Any, Protocol, runtime_checkable

import structlog

log = structlog.get_logger(__name__)

ENTRY_POINT_GROUP = "rigpa_lms.plugins"


@runtime_checkable
class RigpaPlugin(Protocol):
    """Protocol that every Rigpa plugin must satisfy."""

    name: str

    async def startup(self, app: Any) -> None: ...
    async def shutdown(self) -> None: ...
    async def health_check(self) -> bool: ...


class PluginRegistry:
    """Holds all loaded plugin instances."""

    def __init__(self) -> None:
        self._plugins: dict[str, RigpaPlugin] = {}

    def __iter__(self):
        return iter(self._plugins.values())

    def __getitem__(self, name: str) -> RigpaPlugin:
        return self._plugins[name]

    def __contains__(self, name: str) -> bool:
        return name in self._plugins

    def items(self):
        return self._plugins.items()

    def register(self, plugin: RigpaPlugin) -> None:
        if plugin.name in self._plugins:
            log.warning("plugin_already_registered", name=plugin.name)
        self._plugins[plugin.name] = plugin
        log.info("plugin_registered", name=plugin.name)


def load_plugins(registry: PluginRegistry) -> None:
    """Discover and instantiate all installed rigpa_lms.plugins entry points."""
    discovered = entry_points(group=ENTRY_POINT_GROUP)
    for ep in discovered:
        try:
            plugin_cls = ep.load()
            plugin_instance = plugin_cls()
            if not isinstance(plugin_instance, RigpaPlugin):
                log.error(
                    "plugin_protocol_violation",
                    entry_point=ep.name,
                    cls=repr(plugin_cls),
                )
                continue
            registry.register(plugin_instance)
        except Exception as exc:
            log.error("plugin_load_failed", entry_point=ep.name, error=str(exc))
