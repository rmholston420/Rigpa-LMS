"""RigpaPlugin Protocol conformance tests for the Magi plugin.

Slice 5.1 ships the scaffold contract only. These mirror the Phase 2
Slice 2.1 / Phase 4 Slice 4.1 acceptance tests with the class name and
import path swapped to ``MagiPlugin`` / ``rigpa_magi``.

Covers:

- Structural Protocol conformance (``isinstance(plugin, RigpaPlugin)``).
- Required attribute presence and Slice 5.1 pinned values.
- Lifecycle methods are async callables.
- ``health_check()`` returns in under 500 ms without touching I/O.
- Magi's runtime package surface does not leak into other plugin
  namespaces (ADR-007 spirit).
"""

from __future__ import annotations

import asyncio
import inspect
import sys
import time

import pytest
from fastapi import FastAPI
from rigpa.core.plugins import RigpaPlugin
from rigpa_magi.plugin import MagiPlugin


def test_plugin_satisfies_protocol(plugin: MagiPlugin) -> None:
    """``MagiPlugin`` structurally satisfies :class:`RigpaPlugin` (ADR-001)."""
    assert isinstance(plugin, RigpaPlugin)


def test_required_attributes_present(plugin: MagiPlugin) -> None:
    """All five required Protocol attributes exist with the right type."""
    assert isinstance(plugin.name, str) and plugin.name
    assert isinstance(plugin.version, str) and plugin.version
    assert isinstance(plugin.requires, tuple)
    assert all(isinstance(r, str) for r in plugin.requires)
    assert isinstance(plugin.provides, tuple)
    assert all(isinstance(p, str) for p in plugin.provides)
    assert isinstance(plugin.kernel_compat, str) and plugin.kernel_compat


def test_slice_5_1_pinned_values(plugin: MagiPlugin) -> None:
    """Slice 5.1 fixes the plugin identity for the scaffold."""
    assert plugin.name == "magi"
    assert plugin.requires == ()
    assert plugin.provides == ()
    assert plugin.kernel_compat == ">=0.5,<1.0"


def test_lifecycle_methods_are_async(plugin: MagiPlugin) -> None:
    """``startup``, ``shutdown`` and ``health_check`` are coroutine functions."""
    assert inspect.iscoroutinefunction(plugin.startup)
    assert inspect.iscoroutinefunction(plugin.shutdown)
    assert inspect.iscoroutinefunction(plugin.health_check)


@pytest.mark.asyncio
async def test_startup_shutdown_round_trip(plugin: MagiPlugin) -> None:
    """A startup → shutdown cycle transitions the health state predictably."""
    app = FastAPI()
    await plugin.startup(app)
    healthy = await plugin.health_check()
    assert healthy["status"] == "ok"
    await plugin.shutdown()
    degraded = await plugin.health_check()
    assert degraded["status"] == "degraded"


@pytest.mark.asyncio
async def test_health_check_under_500ms(plugin: MagiPlugin) -> None:
    """``health_check()`` must return within the Slice 2.1 budget of 500 ms."""
    app = FastAPI()
    await plugin.startup(app)
    start = time.perf_counter()
    result = await plugin.health_check()
    elapsed_ms = (time.perf_counter() - start) * 1000
    assert result["status"] == "ok"
    assert elapsed_ms < 500, f"health_check took {elapsed_ms:.1f} ms (budget 500 ms)"
    await plugin.shutdown()


def test_plugin_class_is_importable_from_package_root() -> None:
    """The class must be importable from the top-level ``rigpa_magi`` package."""
    from rigpa_magi import MagiPlugin as ReexportedPlugin

    assert ReexportedPlugin is MagiPlugin


def test_no_cross_plugin_imports() -> None:
    """Magi must not depend on any other plugin package (ADR-007 spirit).

    The runtime ``rigpa_magi.*`` surface must not re-export any name from
    another plugin. Real plugins must be swappable without breaking each
    other; the scaffold enforces the invariant from day one.
    """
    import rigpa_magi  # noqa: F401

    forbidden_prefixes = (
        "rigpa_knowsys",
        "rigpa_biolink",
        "rigpa_gnosis",
        "rigpa_forge",
        "rigpa_vlife",
        "rigpa_neurolink",
        "rigpa_plugin_scaffold",
    )
    magi_modules = [name for name in sys.modules if name.startswith("rigpa_magi")]
    for mod_name in magi_modules:
        mod = sys.modules[mod_name]
        for attr in dir(mod):
            for prefix in forbidden_prefixes:
                assert not attr.startswith(prefix), (
                    f"{mod_name} exposes {attr}, which starts with a "
                    f"forbidden cross-plugin prefix ({prefix})"
                )


def test_asyncio_can_run_lifecycle_without_fixture() -> None:
    """Sanity: the coroutine methods work with plain ``asyncio.run`` too."""
    plugin = MagiPlugin()

    async def _cycle() -> dict:
        await plugin.startup(FastAPI())
        result = await plugin.health_check()
        await plugin.shutdown()
        return result

    result = asyncio.run(_cycle())
    assert result["status"] == "ok"
