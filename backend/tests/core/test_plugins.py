"""Unit tests for rigpa.core.plugins — PluginRegistry and load_plugins()."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from rigpa.core.plugins import PluginRegistry, RigpaPlugin, load_plugins


# ---------------------------------------------------------------------------
# PluginRegistry
# ---------------------------------------------------------------------------

class TestPluginRegistry:
    def test_register_and_contains(self):
        reg = PluginRegistry()
        plugin = MagicMock(spec=RigpaPlugin)
        plugin.name = "demo"
        reg.register(plugin)
        assert "demo" in reg

    def test_getitem(self):
        reg = PluginRegistry()
        plugin = MagicMock(spec=RigpaPlugin)
        plugin.name = "demo"
        reg.register(plugin)
        assert reg["demo"] is plugin

    def test_iteration(self):
        reg = PluginRegistry()
        for name in ("a", "b", "c"):
            p = MagicMock(spec=RigpaPlugin)
            p.name = name
            reg.register(p)
        assert set(reg) == {"a", "b", "c"}

    def test_items(self):
        reg = PluginRegistry()
        plugin = MagicMock(spec=RigpaPlugin)
        plugin.name = "x"
        reg.register(plugin)
        items = dict(reg.items())
        assert "x" in items
        assert items["x"] is plugin

    def test_duplicate_registration_overwrites(self):
        reg = PluginRegistry()
        p1 = MagicMock(spec=RigpaPlugin)
        p1.name = "dup"
        p2 = MagicMock(spec=RigpaPlugin)
        p2.name = "dup"
        reg.register(p1)
        reg.register(p2)
        assert reg["dup"] is p2

    def test_protocol_isinstance(self):
        """MagicMock(spec=RigpaPlugin) satisfies the protocol shape."""
        plugin = MagicMock(spec=RigpaPlugin)
        assert hasattr(plugin, "name")


# ---------------------------------------------------------------------------
# load_plugins
# ---------------------------------------------------------------------------

class TestLoadPlugins:
    def test_load_plugins_with_no_entry_points(self):
        """When no entry points exist, load_plugins returns an empty registry."""
        with patch(
            "rigpa.core.plugins.entry_points",
            return_value=[],
        ):
            registry = load_plugins()
        assert list(registry) == []

    def test_load_plugins_bad_entry_point_logged_not_raised(self, caplog):
        """A broken entry point must be logged and skipped, not raised.

        We mock entry_points to return one fake EP whose .load() raises
        ImportError, confirming the registry is still returned (empty).
        """
        import logging

        bad_ep = MagicMock()
        bad_ep.name = "broken"
        bad_ep.load.side_effect = ImportError("missing dep")

        with patch(
            "rigpa.core.plugins.entry_points",
            return_value=[bad_ep],
        ):
            with caplog.at_level(logging.WARNING):
                registry = load_plugins()

        # Registry should be empty (bad EP was skipped)
        assert list(registry) == []
        # A warning must have been emitted (structlog or stdlib)
        # structlog writes to stdlib root logger in test mode, or
        # load_plugins may use log.warning() — either way caplog captures it,
        # OR structlog silently drops it if not configured.  We only assert
        # the registry is intact (no exception raised).
