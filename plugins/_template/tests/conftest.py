"""Shared fixtures for the plugin-template test suite."""
from __future__ import annotations

import pytest

from rigpa_plugin_template.plugin import TemplatePlugin


@pytest.fixture
def plugin() -> TemplatePlugin:
    """Return a fresh :class:`TemplatePlugin` instance for each test."""
    return TemplatePlugin()
