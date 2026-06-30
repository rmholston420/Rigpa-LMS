"""Plugin loader — entry-point discovery and lifecycle management — §4.3.

This module implements three public functions:

``discover_plugins(registry)``
    Iterates the ``rigpa_lms.plugins`` entry-point group, instantiates each
    plugin class, and registers it in *registry*.  Failures are caught and
    logged — they **never** propagate to the caller so the core application
    always starts even if a plugin package is broken or incompatible.

``setup_plugins(registry, app)``
    Calls :meth:`~rigpa_lms.plugins.base.RigpaPlugin.setup` on every
    registered plugin in insertion order.  Failures are caught per-plugin
    so one broken plugin cannot block others.

``teardown_plugins(registry)``
    Calls :meth:`~rigpa_lms.plugins.base.RigpaPlugin.teardown` on every
    registered plugin in **reverse** insertion order (LIFO).  Failures
    are caught per-plugin.
"""
from __future__ import annotations

import logging
from importlib.metadata import entry_points

from fastapi import FastAPI

from rigpa_lms.plugins.registry import PluginRegistry

log = logging.getLogger(__name__)

_ENTRY_POINT_GROUP = "rigpa_lms.plugins"


def discover_plugins(registry: PluginRegistry) -> None:
    """Discover and register all installed Rigpa plugins.

    Iterates the ``rigpa_lms.plugins`` entry-point group (populated by
    ``[project.entry-points."rigpa_lms.plugins"]`` in plugin packages).
    Each entry point is loaded, instantiated, and registered.

    Failures are **always** caught and logged — a broken plugin package
    must never prevent the core application from starting.

    Parameters
    ----------
    registry:
        The :class:`~rigpa_lms.plugins.registry.PluginRegistry` to populate.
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


async def setup_plugins(registry: PluginRegistry, app: FastAPI) -> None:
    """Call :meth:`~rigpa_lms.plugins.base.RigpaPlugin.setup` on all plugins.

    Parameters
    ----------
    registry:
        Populated :class:`~rigpa_lms.plugins.registry.PluginRegistry`.
    app:
        The live :class:`fastapi.FastAPI` application instance.
    """
    for plugin in registry.all():
        try:
            log.info("Setting up plugin: %r", plugin)
            await plugin.setup(app)
        except Exception as exc:  # noqa: BLE001
            log.error(
                "Plugin '%s' setup failed: %s",
                plugin.name,
                exc,
                exc_info=True,
            )


async def teardown_plugins(registry: PluginRegistry) -> None:
    """Call :meth:`~rigpa_lms.plugins.base.RigpaPlugin.teardown` on all plugins.

    Plugins are torn down in **reverse** insertion order (LIFO) to mirror
    typical dependency shutdown ordering.

    Parameters
    ----------
    registry:
        Populated :class:`~rigpa_lms.plugins.registry.PluginRegistry`.
    """
    for plugin in reversed(registry.all()):
        try:
            log.info("Tearing down plugin: %r", plugin)
            await plugin.teardown()
        except Exception as exc:  # noqa: BLE001
            log.error(
                "Plugin '%s' teardown failed: %s",
                plugin.name,
                exc,
                exc_info=True,
            )
