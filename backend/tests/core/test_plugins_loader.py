"""Tests for plugins/ — loader, registry, and re-exported Protocol.

The legacy ABC at ``rigpa.plugins.base`` has been removed (ADR-001).
``RigpaPlugin`` is the runtime-checkable Protocol from ``rigpa.core.plugins``
and is re-exported by :mod:`rigpa.plugins.registry` for backwards-compatible
imports.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from rigpa.core.plugins import RigpaPlugin
from rigpa.plugins.loader import discover_plugins
from rigpa.plugins.registry import PluginRegistry


@pytest.mark.phase1
def test_registry_starts_empty():
    reg = PluginRegistry()
    assert reg.names() == []


@pytest.mark.phase1
def test_registry_register_and_get():
    reg = PluginRegistry()
    plugin = MagicMock(spec=RigpaPlugin)
    plugin.name = "test_plugin"
    reg.register(plugin)
    assert reg.get("test_plugin") is plugin


@pytest.mark.phase1
def test_registry_get_unknown_returns_none():
    reg = PluginRegistry()
    assert reg.get("nonexistent") is None


@pytest.mark.phase1
def test_registry_duplicate_raises():
    reg = PluginRegistry()
    plugin = MagicMock(spec=RigpaPlugin)
    plugin.name = "dupe"
    reg.register(plugin)
    with pytest.raises(Exception):
        reg.register(plugin)


@pytest.mark.phase1
def test_registry_all_returns_registered_plugins():
    reg = PluginRegistry()
    p1 = MagicMock(spec=RigpaPlugin)
    p1.name = "a"
    p2 = MagicMock(spec=RigpaPlugin)
    p2.name = "b"
    reg.register(p1)
    reg.register(p2)
    assert len(reg.all()) == 2


@pytest.mark.phase1
def test_registry_names_returns_name_list():
    reg = PluginRegistry()
    p = MagicMock(spec=RigpaPlugin)
    p.name = "myplugin"
    reg.register(p)
    assert "myplugin" in reg.names()


@pytest.mark.phase1
def test_discover_plugins_returns_none():
    """discover_plugins returns None regardless of how many EPs are found."""
    reg = PluginRegistry()
    with patch("rigpa.plugins.loader.entry_points", return_value=[]):
        result = discover_plugins(reg)
    assert result is None


@pytest.mark.phase1
def test_discover_plugins_registry_unchanged_when_no_eps():
    """With no entry points, discover_plugins must not register anything.

    The real environment may have a ``neurolink`` entry point from the
    workspace package; we patch ``entry_points`` to isolate the unit test.
    """
    reg = PluginRegistry()
    with patch("rigpa.plugins.loader.entry_points", return_value=[]):
        discover_plugins(reg)
    assert reg.names() == []


@pytest.mark.phase1
def test_rigpa_plugin_re_exported_from_registry():
    """RigpaPlugin must remain importable from rigpa.plugins.registry for back-compat."""
    from rigpa.plugins.registry import RigpaPlugin as ReExported

    assert ReExported is RigpaPlugin


@pytest.mark.phase1
def test_core_plugins_importable():
    """core/plugins.py must import cleanly."""
    from rigpa.core import plugins as cp

    assert hasattr(cp, "load_plugins")
    assert hasattr(cp, "PluginRegistry")
    assert hasattr(cp, "RigpaPlugin")
    assert hasattr(cp, "topological_sort")
    assert hasattr(cp, "CycleDetectedError")
