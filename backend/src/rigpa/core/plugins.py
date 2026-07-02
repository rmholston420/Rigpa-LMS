"""rigpa.core.plugins — Runtime-checkable Protocol contract for Rigpa-LMS plugins.

ADR-001 (Plugin architecture) + ADR-009 (Dependency declaration).

This module is the single source of truth for the plugin contract. The legacy
:mod:`rigpa.plugins.base` ABC has been removed; all plugins now satisfy the
structural :class:`RigpaPlugin` Protocol below.

Required Protocol
─────────────────
Every plugin must declare five attributes and three async lifecycle methods:

``name: str``                  Unique snake_case identifier (e.g. ``"neurolink"``).
``version: str``               Semantic version of the plugin package.
``requires: tuple[str, ...]``  Plugin names that must load *before* this one.
``provides: tuple[str, ...]``  Capability tags this plugin offers downstream.
``kernel_compat: str``         PEP 440 version spec, e.g. ``">=0.1,<1.0"``.
``async startup(app)``         Initialise resources; mount routers; called on boot.
``async shutdown()``           Release resources; called on graceful shutdown.
``async health_check() -> dict``  Return ``{"status": "ok" | "degraded" | ...}``.

Optional Protocols
──────────────────
Plugins may *additionally* satisfy any combination of:

``HasRouter``           Expose a FastAPI :class:`~fastapi.APIRouter`.
``HasMCPServer``        Expose an MCP server object (lazy type).
``HasMigrations``       Declare an Alembic migrations directory.
``HasEventHandlers``    Provide a mapping of event names to handler callables.

Loader semantics
────────────────
:func:`load_plugins` discovers entry points in the ``rigpa.plugins`` group,
instantiates them, validates each against :class:`RigpaPlugin`, and registers
them in :class:`PluginRegistry` (insertion order). Topological ordering by
``requires`` is exposed via :func:`topological_sort` and is applied by the
loader in :mod:`rigpa.plugins.loader` before ``startup`` is called.

Cycles in the ``requires`` graph raise :class:`CycleDetectedError`.
"""

from __future__ import annotations

from importlib.metadata import entry_points
from pathlib import Path
from typing import Any, Iterator, Protocol, runtime_checkable

import structlog
from fastapi import APIRouter, FastAPI

log = structlog.get_logger(__name__)

ENTRY_POINT_GROUP = "rigpa.plugins"


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class CycleDetectedError(RuntimeError):
    """Raised when the plugin ``requires`` graph contains a cycle (ADR-009)."""


# ---------------------------------------------------------------------------
# Core Protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class RigpaPlugin(Protocol):
    """Structural contract every Rigpa-LMS plugin must satisfy (ADR-001, ADR-009)."""

    name: str
    version: str
    requires: tuple[str, ...]
    provides: tuple[str, ...]
    kernel_compat: str

    async def startup(self, app: FastAPI) -> None: ...
    async def shutdown(self) -> None: ...
    async def health_check(self) -> dict[str, Any]: ...


# ---------------------------------------------------------------------------
# Optional capability Protocols
# ---------------------------------------------------------------------------


@runtime_checkable
class HasRouter(Protocol):
    """Plugin exposes a FastAPI router for the core app to mount."""

    def get_router(self) -> APIRouter: ...


@runtime_checkable
class HasMCPServer(Protocol):
    """Plugin exposes an MCP server object (type imported lazily by consumers)."""

    def get_mcp_server(self) -> object: ...


@runtime_checkable
class HasMigrations(Protocol):
    """Plugin declares an Alembic migrations directory."""

    migrations_path: Path


@runtime_checkable
class HasEventHandlers(Protocol):
    """Plugin provides event-name → handler callable mappings."""

    def get_event_handlers(self) -> dict[str, object]: ...


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


class PluginRegistry:
    """In-memory mapping of plugin name → plugin instance.

    Iteration yields plugin instances (values), not names. ``in`` checks names.
    """

    def __init__(self) -> None:
        self._plugins: dict[str, RigpaPlugin] = {}

    # --- dict-like behaviour ------------------------------------------------

    def __iter__(self) -> Iterator[RigpaPlugin]:
        return iter(self._plugins.values())

    def __getitem__(self, name: str) -> RigpaPlugin:
        return self._plugins[name]

    def __contains__(self, name: object) -> bool:
        return name in self._plugins

    def __len__(self) -> int:
        return len(self._plugins)

    def __repr__(self) -> str:
        return f"<PluginRegistry plugins={self.names()!r}>"

    # --- legacy / convenience API (preserved for main.py + health.py) ------

    def items(self) -> Any:
        return self._plugins.items()

    def all(self) -> list[RigpaPlugin]:
        """Return all registered plugins as a list (insertion order)."""
        return list(self._plugins.values())

    def names(self) -> list[str]:
        """Return registered plugin names in insertion order."""
        return list(self._plugins.keys())

    def get(self, name: str) -> RigpaPlugin | None:
        """Return the plugin with ``name`` or ``None`` if not registered."""
        return self._plugins.get(name)

    def find_by_capability(self, tag: str) -> RigpaPlugin | None:
        """Return the first plugin advertising ``tag`` in ``provides`` (or ``None``).

        Capability tags let consumers resolve a provider generically
        (ADR-036) without hard-coding a plugin name. Insertion order is
        preserved so the result is deterministic.
        """
        for plugin in self._plugins.values():
            if tag in plugin.provides:
                return plugin
        return None

    def register(self, plugin: RigpaPlugin) -> None:
        """Register a plugin instance.

        Duplicate names overwrite (log a warning) — this preserves the
        behaviour expected by :mod:`rigpa.core.plugins` tests. The legacy
        :mod:`rigpa.plugins.registry` wrapper enforces uniqueness for callers
        that rely on the strict semantics.
        """
        if plugin.name in self._plugins:
            log.warning("plugin_already_registered", name=plugin.name)
        self._plugins[plugin.name] = plugin
        log.info("plugin_registered", name=plugin.name)


# ---------------------------------------------------------------------------
# Topological sort over `requires`
# ---------------------------------------------------------------------------


def topological_sort(plugins: list[RigpaPlugin]) -> list[RigpaPlugin]:
    """Return ``plugins`` reordered so every plugin appears after its dependencies.

    Implements Kahn's algorithm. Plugins listed in ``requires`` that are not
    present in ``plugins`` are treated as already satisfied (the kernel boot
    guard validates hard requirements separately).

    Raises
    ------
    CycleDetectedError
        If the ``requires`` graph contains a cycle.
    """
    by_name: dict[str, RigpaPlugin] = {p.name: p for p in plugins}
    # In-degree counts only dependencies that are present in this batch.
    in_degree: dict[str, int] = {p.name: 0 for p in plugins}
    edges: dict[str, list[str]] = {p.name: [] for p in plugins}

    for plugin in plugins:
        for dep in plugin.requires:
            if dep in by_name:
                edges[dep].append(plugin.name)
                in_degree[plugin.name] += 1

    # Deterministic order: iterate plugins in their original sequence.
    ready: list[str] = [p.name for p in plugins if in_degree[p.name] == 0]
    ordered: list[RigpaPlugin] = []
    while ready:
        # Pop from the front to preserve insertion order among independent nodes.
        current = ready.pop(0)
        ordered.append(by_name[current])
        for successor in edges[current]:
            in_degree[successor] -= 1
            if in_degree[successor] == 0:
                ready.append(successor)

    if len(ordered) != len(plugins):
        unresolved = [name for name, deg in in_degree.items() if deg > 0]
        raise CycleDetectedError(
            f"Cycle detected in plugin requires graph; unresolved: {unresolved!r}"
        )

    return ordered


# ---------------------------------------------------------------------------
# Entry-point discovery
# ---------------------------------------------------------------------------


def load_plugins(registry: PluginRegistry) -> None:
    """Discover and instantiate all installed ``rigpa.plugins`` entry points.

    Each entry point is loaded, instantiated with no arguments, and registered
    only if it satisfies the :class:`RigpaPlugin` Protocol. Failures are caught
    and logged — they never propagate so the core app boots even with a broken
    plugin package.
    """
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
        except Exception as exc:  # noqa: BLE001
            log.error("plugin_load_failed", entry_point=ep.name, error=str(exc))


__all__ = [
    "ENTRY_POINT_GROUP",
    "CycleDetectedError",
    "HasEventHandlers",
    "HasMCPServer",
    "HasMigrations",
    "HasRouter",
    "PluginRegistry",
    "RigpaPlugin",
    "load_plugins",
    "topological_sort",
]
