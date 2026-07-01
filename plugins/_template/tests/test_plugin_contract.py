"""RigpaPlugin Protocol conformance tests for the template scaffold.

These mirror the Phase 2 Slice 2.1 acceptance tests so downstream plugins
(Knowsys, Biolink, Gnosis, ...) can copy them verbatim and only rename
the imported class.

Covers:

- Structural Protocol conformance (``isinstance(plugin, RigpaPlugin)``).
- Required attribute presence and types (``requires``, ``provides``,
  ``kernel_compat``).
- Lifecycle methods are async callables.
- ``health_check()`` returns in under 500 ms without touching I/O
  (Slice 2.1 acceptance budget).
"""
from __future__ import annotations

import asyncio
import inspect
import time

import pytest
from fastapi import FastAPI

from rigpa.core.plugins import RigpaPlugin
from rigpa_plugin_template.plugin import TemplatePlugin


def test_plugin_satisfies_protocol(plugin: TemplatePlugin) -> None:
    """``TemplatePlugin`` structurally satisfies :class:`RigpaPlugin` (ADR-001)."""
    assert isinstance(plugin, RigpaPlugin)


def test_required_attributes_present(plugin: TemplatePlugin) -> None:
    """All five required Protocol attributes exist with the right type."""
    assert isinstance(plugin.name, str) and plugin.name
    assert isinstance(plugin.version, str) and plugin.version
    assert isinstance(plugin.requires, tuple)
    assert all(isinstance(r, str) for r in plugin.requires)
    assert isinstance(plugin.provides, tuple)
    assert all(isinstance(p, str) for p in plugin.provides)
    assert isinstance(plugin.kernel_compat, str) and plugin.kernel_compat


def test_lifecycle_methods_are_async(plugin: TemplatePlugin) -> None:
    """``startup``, ``shutdown`` and ``health_check`` are coroutine functions."""
    assert inspect.iscoroutinefunction(plugin.startup)
    assert inspect.iscoroutinefunction(plugin.shutdown)
    assert inspect.iscoroutinefunction(plugin.health_check)


@pytest.mark.asyncio
async def test_startup_shutdown_round_trip(plugin: TemplatePlugin) -> None:
    """A startup → shutdown cycle transitions the health state predictably."""
    app = FastAPI()
    await plugin.startup(app)
    healthy = await plugin.health_check()
    assert healthy["status"] == "ok"
    await plugin.shutdown()
    degraded = await plugin.health_check()
    assert degraded["status"] == "degraded"


@pytest.mark.asyncio
async def test_health_check_under_500ms(plugin: TemplatePlugin) -> None:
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
    """Forkers copy the package layout — the class must be importable from the top."""
    from rigpa_plugin_template import TemplatePlugin as ReexportedPlugin

    assert ReexportedPlugin is TemplatePlugin


def test_no_cross_plugin_imports() -> None:
    """Template must not depend on any other plugin package (ADR-007 spirit).

    Rationale: real plugins must be swappable without breaking each other.
    The scaffold enforces the invariant from day one so contract tests in
    downstream plugins can copy this pattern.
    """
    import rigpa_plugin_template  # noqa: F401
    import sys

    forbidden_prefixes = ("rigpa_knowsys", "rigpa_biolink", "rigpa_gnosis",
                          "rigpa_magi", "rigpa_forge", "rigpa_vlife",
                          "rigpa_neurolink")
    template_modules = [
        name for name in sys.modules
        if name.startswith("rigpa_plugin_template")
    ]
    for mod_name in template_modules:
        mod = sys.modules[mod_name]
        for attr in dir(mod):
            for prefix in forbidden_prefixes:
                assert not attr.startswith(prefix), (
                    f"{mod_name} exposes {attr}, which starts with a "
                    f"forbidden cross-plugin prefix ({prefix})"
                )


def test_asyncio_can_run_lifecycle_without_fixture() -> None:
    """Sanity: the coroutine methods work with plain ``asyncio.run`` too."""
    plugin = TemplatePlugin()

    async def _cycle() -> dict:
        await plugin.startup(FastAPI())
        result = await plugin.health_check()
        await plugin.shutdown()
        return result

    result = asyncio.run(_cycle())
    assert result["status"] == "ok"
