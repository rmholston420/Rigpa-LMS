"""Tests for plugins/ — loader, registry, base.

discover_plugins(registry) takes a PluginRegistry and returns None.
With no entry points installed in the test env, it is a no-op.
"""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from rigpa_lms.plugins.registry import PluginRegistry
from rigpa_lms.plugins.loader import discover_plugins
from rigpa_lms.plugins.base import RigpaPlugin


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


def test_discover_plugins_returns_none():
    """With no rigpa_lms.plugins entry points installed, discover_plugins is a no-op."""
    reg = PluginRegistry()
    result = discover_plugins(reg)
    assert result is None


def test_discover_plugins_registry_unchanged_when_no_eps():
    reg = PluginRegistry()
    discover_plugins(reg)
    assert reg.names() == []


def test_rigpa_plugin_base_importable():
    assert RigpaPlugin is not None


def test_core_plugins_importable():
    """core/plugins.py must import cleanly after structlog fix."""
    from rigpa_lms.core import plugins as cp
    assert hasattr(cp, "load_plugins")
    assert hasattr(cp, "PluginRegistry")
