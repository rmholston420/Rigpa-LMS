"""Shared fixtures for the plugin-scaffold test suite."""

from __future__ import annotations

import pytest
from rigpa_plugin_scaffold.plugin import ScaffoldPlugin


@pytest.fixture
def plugin() -> ScaffoldPlugin:
    """Return a fresh :class:`ScaffoldPlugin` instance for each test."""
    return ScaffoldPlugin()
