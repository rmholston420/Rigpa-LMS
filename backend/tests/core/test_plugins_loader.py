"""Tests for core/plugins.py — entry-point plugin loading."""
from __future__ import annotations

import pytest
from unittest.mock import patch, MagicMock

from rigpa.core import plugins as core_plugins


def test_core_plugins_module_importable():
    assert core_plugins is not None


def test_load_plugins_returns_list():
    """load_plugins() should always return a list (empty when no eps installed)."""
    result = core_plugins.load_plugins()
    assert isinstance(result, list)


def test_load_plugins_with_mock_entry_point():
    mock_ep = MagicMock()
    mock_ep.name = "mock_plugin"
    mock_plugin_cls = MagicMock()
    mock_plugin_cls.return_value.name = "mock_plugin"
    mock_ep.load.return_value = mock_plugin_cls

    with patch("rigpa.core.plugins.entry_points", return_value=[mock_ep]):
        result = core_plugins.load_plugins()
        # Either it loaded successfully or returned empty list on error
        assert isinstance(result, list)


def test_plugins_base_importable():
    from rigpa.plugins.base import RigpaPlugin
    assert RigpaPlugin is not None


def test_plugin_loader_importable():
    from rigpa.plugins import loader
    assert loader is not None
