"""Unit tests for the plugin discovery and registry subsystem.

Tests verify:
- ``discover_plugins(registry)`` populates a PluginRegistry (empty is fine
  when no entry points are installed in the test environment).
- ``PluginRegistry`` correctly registers, retrieves, and rejects duplicates.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from rigpa_lms.plugins.loader import discover_plugins
from rigpa_lms.plugins.registry import PluginRegistry


def test_discover_plugins_returns_list():
    """discover_plugins(registry) must populate registry.all() with a list.

    In the test environment no rigpa_lms.plugins entry points are installed,
    so the result will be an empty list — that is correct and expected.
    """
    registry = PluginRegistry()
    discover_plugins(registry)
    assert isinstance(registry.all(), list)


def test_discover_plugins_elements_have_name():
    """Every plugin registered by discover_plugins must expose a 'name' attribute."""
    registry = PluginRegistry()
    discover_plugins(registry)
    for plugin in registry.all():
        assert hasattr(plugin, "name"), f"Plugin {plugin!r} missing 'name' attribute"


def test_registry_starts_empty():
    """A fresh PluginRegistry must have no plugins."""
    registry = PluginRegistry()
    assert registry.all() == []
    assert registry.names() == []


def test_registry_register_and_get():
    """Registering a mock plugin must make it retrievable by name."""
    registry = PluginRegistry()
    mock_plugin = MagicMock()
    mock_plugin.name = "test-plugin"

    registry.register(mock_plugin)
    assert registry.get("test-plugin") is mock_plugin


def test_registry_get_unknown_returns_none():
    """Getting an unregistered name must return None, not raise."""
    registry = PluginRegistry()
    result = registry.get("does-not-exist")
    assert result is None


def test_registry_duplicate_raises():
    """Registering the same plugin name twice must raise ValueError."""
    registry = PluginRegistry()
    mock_plugin = MagicMock()
    mock_plugin.name = "dup"

    registry.register(mock_plugin)
    with pytest.raises(ValueError, match="dup"):
        registry.register(mock_plugin)


def test_registry_all_returns_registered_plugins():
    """PluginRegistry.all() must return all registered plugins."""
    registry = PluginRegistry()
    p1 = MagicMock()
    p1.name = "alpha"
    p2 = MagicMock()
    p2.name = "beta"

    registry.register(p1)
    registry.register(p2)

    result = registry.all()
    assert len(result) == 2
    assert p1 in result
    assert p2 in result


def test_registry_names_returns_name_list():
    """PluginRegistry.names() must return a list of registered plugin names."""
    registry = PluginRegistry()
    p = MagicMock()
    p.name = "gamma"
    registry.register(p)

    assert "gamma" in registry.names()
