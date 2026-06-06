"""Unit tests for rigpa.core.plugins — PluginRegistry and load_plugins."""
from __future__ import annotations

from typing import Any

import pytest

from rigpa.core.plugins import PluginRegistry, RigpaPlugin, load_plugins


class MockPlugin:
    """Minimal concrete plugin that satisfies the RigpaPlugin protocol."""

    name: str = "mock"

    async def startup(self, app: Any) -> None:
        pass

    async def shutdown(self) -> None:
        pass

    async def health_check(self) -> bool:
        return True


class AnotherPlugin:
    name: str = "another"

    async def startup(self, app: Any) -> None:
        pass

    async def shutdown(self) -> None:
        pass

    async def health_check(self) -> bool:
        return True


class TestPluginRegistry:
    def test_register_and_contains(self):
        registry = PluginRegistry()
        plugin = MockPlugin()
        registry.register(plugin)
        assert "mock" in registry

    def test_getitem(self):
        registry = PluginRegistry()
        plugin = MockPlugin()
        registry.register(plugin)
        assert registry["mock"] is plugin

    def test_iteration(self):
        registry = PluginRegistry()
        registry.register(MockPlugin())
        registry.register(AnotherPlugin())
        names = {p.name for p in registry}
        assert names == {"mock", "another"}

    def test_items(self):
        registry = PluginRegistry()
        registry.register(MockPlugin())
        items = dict(registry.items())
        assert "mock" in items

    def test_duplicate_registration_overwrites(self):
        registry = PluginRegistry()
        p1 = MockPlugin()
        p2 = MockPlugin()
        registry.register(p1)
        registry.register(p2)
        # Second registration wins (log warning emitted but no exception)
        assert registry["mock"] is p2

    def test_protocol_isinstance(self):
        plugin = MockPlugin()
        # RigpaPlugin is a runtime_checkable Protocol
        assert isinstance(plugin, RigpaPlugin)


class TestLoadPlugins:
    def test_load_plugins_with_no_entry_points(self):
        """load_plugins with an empty entry point group must not raise."""
        registry = PluginRegistry()
        # In the test environment there are no rigpa.plugins entry points.
        # load_plugins should exit cleanly with an empty registry.
        load_plugins(registry)
        # No assertions needed beyond confirming no exception was raised.

    def test_load_plugins_bad_entry_point_logged_not_raised(self, mocker):
        """A bad entry point (ImportError) must be logged, not propagated."""
        fake_ep = mocker.MagicMock()
        fake_ep.name = "bad_plugin"
        fake_ep.load.side_effect = ImportError("module not found")

        mocker.patch(
            "rigpa.core.plugins.entry_points",
            return_value=[fake_ep],
        )
        registry = PluginRegistry()
        # Must not raise
        load_plugins(registry)
        assert "bad_plugin" not in registry
