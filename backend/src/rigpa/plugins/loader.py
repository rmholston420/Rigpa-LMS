"""Entry-point plugin discovery — §4.3.

Discovery uses ``importlib.metadata`` to find all distributions that
declare the ``rigpa.plugins`` entry-point group.  Every discovered
plugin class is instantiated and collected into a list.

Critical contract: **failures during discovery must never prevent the
core application from starting.**  Each plugin that fails to load is
logged with a full traceback and silently skipped.
"""
from __future__ import annotations

import importlib.metadata
import logging
from typing import TYPE_CHECKING

from rigpa.plugins.base import RigpaPlugin
from rigpa.plugins.registry import PluginRegistry

if TYPE_CHECKING:
    from fastapi import FastAPI

log = logging.getLogger(__name__)

# The entry-point group name all plugins must declare.
_ENTRY_POINT_GROUP = "rigpa.plugins"


def discover_plugins() -> list[RigpaPlugin]:
    """Discover all plugins registered under the ``rigpa.plugins`` entry-point group.

    Returns a list of **instantiated** plugin objects.  Plugins that fail
    to import or instantiate are logged and excluded from the result — they
    will never cause the application startup to abort.
    """
    plugins: list[RigpaPlugin] = []

    try:
        entry_points = importlib.metadata.entry_points(group=_ENTRY_POINT_GROUP)
    except Exception:  # pragma: no cover
        log.exception("Failed to enumerate entry-point group '%s'", _ENTRY_POINT_GROUP)
        return plugins

    for ep in entry_points:
        try:
            plugin_cls = ep.load()
            plugin = plugin_cls()
            if not isinstance(plugin, RigpaPlugin):
                log.warning(
                    "Entry point '%s' loaded class %r which is not a RigpaPlugin subclass — skipping.",
                    ep.name,
                    plugin_cls,
                )
                continue
            plugins.append(plugin)
            log.info(
                "Discovered plugin '%s' (version=%s) from entry-point '%s'.",
                plugin.name,
                plugin.version,
                ep.name,
            )
        except Exception:  # noqa: BLE001
            log.exception(
                "Failed to load plugin from entry-point '%s=%s' — plugin will be unavailable.",
                ep.name,
                ep.value,
            )

    return plugins


async def setup_plugins(app: "FastAPI", registry: PluginRegistry) -> None:
    """Discover all entry-point plugins, register them, and call ``setup()``.

    Mounts each plugin's router (if any) onto *app* and registers the
    plugin instance in *registry*.  Failures in individual plugin
    ``setup()`` calls are caught, logged, and do not abort startup.

    The *registry* is stored on ``app.state.plugin_registry`` so that
    the health endpoint and other subsystems can iterate plugins.
    """
    app.state.plugin_registry = registry
    plugins = discover_plugins()

    for plugin in plugins:
        # Register first so it appears in /health even if setup fails.
        try:
            registry.register(plugin)
        except ValueError:
            log.warning(
                "Plugin '%s' was already registered — skipping duplicate.",
                plugin.name,
            )
            continue

        try:
            await plugin.setup(app)
            log.info("Plugin '%s' setup complete.", plugin.name)

            # Mount the plugin's router if it provides one.
            router = plugin.get_router()
            if router is not None:
                app.include_router(router)
                log.info("Mounted router for plugin '%s'.", plugin.name)

        except Exception:  # noqa: BLE001
            log.exception(
                "Plugin '%s' setup failed — plugin will be in degraded state.",
                plugin.name,
            )


async def teardown_plugins(registry: PluginRegistry) -> None:
    """Call ``teardown()`` on all registered plugins in reverse registration order.

    Failures in individual plugin ``teardown()`` calls are caught and logged
    so that other plugins' teardown routines still execute.
    """
    for plugin in reversed(registry.all()):
        try:
            await plugin.teardown()
            log.info("Plugin '%s' torn down.", plugin.name)
        except Exception:  # noqa: BLE001
            log.exception("Plugin '%s' teardown failed.", plugin.name)
