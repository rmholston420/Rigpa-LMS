"""Tests for plugins/ — loader, registry, base.

Does NOT import rigpa.core.plugins directly to avoid the entry-point
discovery path; tests the plugins/ package (loader, registry, base) which
is what the coverage report shows as uncovered.
"""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from rigpa.plugins.registry import PluginRegistry
from rigpa.plugins.loader import discover_plugins
from rigpa.plugins.base import RigpaPlugin


def test_registry_starts_empty():
    reg = PluginRegistry()
    assert reg.names() == []


def test_registry_register_and_get():
    reg = PluginRegistry()
    plugin = MagicMock(spec=RigpaPlugin)
    plugin.name = "test_plugin"
    reg.register(plugin)
    assert reg.get("test_plugin") is plugin


def test_registry_get_unknown_returns_none():
    reg = PluginRegistry()
    assert reg.get("nonexistent") is None


def test_registry_duplicate_raises():
    reg = PluginRegistry()
    plugin = MagicMock(spec=RigpaPlugin)
    plugin.name = "dupe"
    reg.register(plugin)
    with pytest.raises(Exception):
        reg.register(plugin)


def test_registry_all_returns_registered_plugins():
    reg = PluginRegistry()
    p1 = MagicMock(spec=RigpaPlugin)
    p1.name = "a"
    p2 = MagicMock(spec=RigpaPlugin)
    p2.name = "b"
    reg.register(p1)
    reg.register(p2)
    assert len(reg.all()) == 2


def test_registry_names_returns_name_list():
    reg = PluginRegistry()
    p = MagicMock(spec=RigpaPlugin)
    p.name = "myplugin"
    reg.register(p)
    assert "myplugin" in reg.names()


def test_discover_plugins_returns_list():
    result = discover_plugins()
    assert isinstance(result, list)


def test_discover_plugins_elements_have_name():
    result = discover_plugins()
    for plugin in result:
        assert hasattr(plugin, "name")


def test_rigpa_plugin_base_importable():
    assert RigpaPlugin is not None


def test_core_plugins_importable():
    """core/plugins.py must import cleanly after get_logger fix."""
    from rigpa.core import plugins as cp
    assert cp is not None
    assert hasattr(cp, "load_plugins")
    assert hasattr(cp, "PluginRegistry")
