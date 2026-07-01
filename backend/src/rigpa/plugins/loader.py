"""Plugin loader — entry-point discovery + lifecycle (ADR-001, ADR-009).

Public surface
──────────────
``discover_plugins(registry)``
    Iterates the ``rigpa.plugins`` entry-point group and registers each
    plugin instance that satisfies :class:`~rigpa.core.plugins.RigpaPlugin`.
    Failures are caught and logged — they never propagate.

``setup_plugins(registry, app)``
    Topologically orders plugins by ``requires`` (ADR-009) and invokes
    :meth:`~rigpa.core.plugins.RigpaPlugin.startup` on each. Per-plugin
    failures are caught so one broken plugin cannot block the others. If
    the dependency graph contains a cycle the loader falls back to
    insertion order and logs ``plugin_topological_sort_failed``.

``teardown_plugins(registry)``
    Invokes :meth:`~rigpa.core.plugins.RigpaPlugin.shutdown` in **reverse**
    topological order (LIFO). Per-plugin failures are caught.
"""

from __future__ import annotations

import logging
from importlib.metadata import entry_points

from fastapi import FastAPI

from rigpa.core.plugins import (
    CycleDetectedError,
    RigpaPlugin,
    topological_sort,
)
from rigpa.plugins.registry import PluginRegistry

log = logging.getLogger(__name__)

_ENTRY_POINT_GROUP = "rigpa.plugins"


def discover_plugins(registry: PluginRegistry) -> None:
    """Discover and register all installed Rigpa plugins.

    Iterates the ``rigpa.plugins`` entry-point group, loads each entry point,
    instantiates it, validates it against the :class:`RigpaPlugin` Protocol,
    and registers it. A broken plugin package must never prevent the core
    application from starting.
    """
    try:
        eps = entry_points(group=_ENTRY_POINT_GROUP)
    except Exception as exc:  # noqa: BLE001
        log.error("Failed to read entry points for group '%s': %s", _ENTRY_POINT_GROUP, exc)
        return

    for ep in eps:
        try:
            log.debug("Loading plugin entry point: %s", ep.name)
            plugin_class = ep.load()
            plugin_instance = plugin_class()
            if not isinstance(plugin_instance, RigpaPlugin):
                log.error(
                    "Plugin '%s' does not satisfy RigpaPlugin Protocol; skipping.",
                    ep.name,
                )
                continue
            registry.register(plugin_instance)
            log.info("Plugin registered: %r", plugin_instance)
        except Exception as exc:  # noqa: BLE001
            log.error(
                "Failed to load plugin '%s' from entry point '%s': %s",
                ep.name,
                ep.value,
                exc,
                exc_info=True,
            )
            # Do NOT re-raise — keep going and start without this plugin.


def _ordered_plugins(registry: PluginRegistry) -> list[RigpaPlugin]:
    """Return registered plugins in topological order (fallback: insertion order)."""
    plugins = registry.all()
    try:
        return topological_sort(plugins)
    except CycleDetectedError as exc:
        log.error("plugin_topological_sort_failed: %s; falling back to insertion order", exc)
        return plugins


async def setup_plugins(registry: PluginRegistry, app: FastAPI) -> None:
    """Call :meth:`~rigpa.core.plugins.RigpaPlugin.startup` on every plugin.

    Plugins are started in topological order so each plugin's ``requires``
    are guaranteed to be already started.
    """
    for plugin in _ordered_plugins(registry):
        try:
            log.info("Starting up plugin: %r", plugin)
            await plugin.startup(app)
        except Exception as exc:  # noqa: BLE001
            log.error(
                "Plugin '%s' startup failed: %s",
                plugin.name,
                exc,
                exc_info=True,
            )


async def teardown_plugins(registry: PluginRegistry) -> None:
    """Call :meth:`~rigpa.core.plugins.RigpaPlugin.shutdown` on every plugin.

    Plugins are torn down in **reverse** topological order (LIFO).
    """
    for plugin in reversed(_ordered_plugins(registry)):
        try:
            log.info("Shutting down plugin: %r", plugin)
            await plugin.shutdown()
        except Exception as exc:  # noqa: BLE001
            log.error(
                "Plugin '%s' shutdown failed: %s",
                plugin.name,
                exc,
                exc_info=True,
            )
