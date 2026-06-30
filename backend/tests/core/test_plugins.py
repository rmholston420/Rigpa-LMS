"""Unit tests for rigpa.core.plugins — PluginRegistry and load_plugins().

Key API facts (verified from source):
  - PluginRegistry.__iter__ yields plugin *instances* (values), not names.
  - PluginRegistry.__contains__ checks *names* (keys).
  - load_plugins(registry) takes a PluginRegistry argument, returns None.
  - RigpaPlugin is @runtime_checkable Protocol with the six required fields
    (name, version, requires, provides, kernel_compat, startup/shutdown/health_check)
    — MagicMock does NOT satisfy it via isinstance(); use a real stub class.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from rigpa.core.plugins import PluginRegistry, RigpaPlugin, load_plugins

# ---------------------------------------------------------------------------
# Minimal real plugin stub that satisfies the RigpaPlugin Protocol
# ---------------------------------------------------------------------------


class _StubPlugin:
    """Minimal class that satisfies the RigpaPlugin structural protocol."""

    version: str = "1.0.0"
    requires: tuple[str, ...] = ()
    provides: tuple[str, ...] = ()
    kernel_compat: str = ">=0.1"

    def __init__(self, name: str) -> None:
        self.name = name

    async def startup(self, app):
        pass

    async def shutdown(self):
        pass

    async def health_check(self) -> dict:
        return {"status": "ok"}


# ---------------------------------------------------------------------------
# PluginRegistry
# ---------------------------------------------------------------------------


@pytest.mark.phase1
class TestPluginRegistry:
    def test_register_and_contains(self):
        reg = PluginRegistry()
        reg.register(_StubPlugin("demo"))
        assert "demo" in reg

    def test_getitem(self):
        reg = PluginRegistry()
        plugin = _StubPlugin("demo")
        reg.register(plugin)
        assert reg["demo"] is plugin

    def test_iteration(self):
        """__iter__ yields plugin instances; collect names via .name attribute."""
        reg = PluginRegistry()
        for n in ("a", "b", "c"):
            reg.register(_StubPlugin(n))
        names = {p.name for p in reg}
        assert names == {"a", "b", "c"}

    def test_items(self):
        reg = PluginRegistry()
        plugin = _StubPlugin("x")
        reg.register(plugin)
        items = dict(reg.items())
        assert "x" in items
        assert items["x"] is plugin

    def test_duplicate_registration_overwrites(self):
        reg = PluginRegistry()
        p1 = _StubPlugin("dup")
        p2 = _StubPlugin("dup")
        reg.register(p1)
        reg.register(p2)
        assert reg["dup"] is p2

    def test_protocol_isinstance(self):
        """A class with all Protocol members satisfies isinstance check."""
        plugin = _StubPlugin("proto")
        assert isinstance(plugin, RigpaPlugin)


# ---------------------------------------------------------------------------
# load_plugins
# ---------------------------------------------------------------------------


@pytest.mark.phase1
class TestLoadPlugins:
    def test_load_plugins_with_no_entry_points(self):
        """When no entry points exist, registry remains empty."""
        reg = PluginRegistry()
        with patch("rigpa.core.plugins.entry_points", return_value=[]):
            load_plugins(reg)
        assert list(reg) == []

    def test_load_plugins_registers_valid_plugin(self):
        """A valid entry point whose load() returns a plugin class is registered."""
        reg = PluginRegistry()

        good_ep = MagicMock()
        good_ep.name = "stub"
        good_ep.load.return_value = lambda: _StubPlugin("stub")

        with patch("rigpa.core.plugins.entry_points", return_value=[good_ep]):
            load_plugins(reg)

        assert "stub" in reg

    def test_load_plugins_bad_entry_point_skipped(self, caplog):
        """A broken entry point is logged and skipped; registry stays intact."""
        import logging

        reg = PluginRegistry()
        bad_ep = MagicMock()
        bad_ep.name = "broken"
        bad_ep.load.side_effect = ImportError("missing dep")

        with patch("rigpa.core.plugins.entry_points", return_value=[bad_ep]):
            with caplog.at_level(logging.WARNING):
                load_plugins(reg)

        assert list(reg) == []

    def test_load_plugins_protocol_violation_skipped(self):
        """A plugin that does not satisfy RigpaPlugin protocol is skipped."""
        reg = PluginRegistry()

        class BadPlugin:
            """Missing startup/shutdown/health_check — protocol violation."""

            name = "bad"

        bad_ep = MagicMock()
        bad_ep.name = "bad"
        bad_ep.load.return_value = BadPlugin

        with patch("rigpa.core.plugins.entry_points", return_value=[bad_ep]):
            load_plugins(reg)

        assert "bad" not in reg
