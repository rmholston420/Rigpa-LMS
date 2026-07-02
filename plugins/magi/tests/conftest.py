"""Shared fixtures for the Magi plugin test suite."""

from __future__ import annotations

import pytest
from rigpa_magi.plugin import MagiPlugin


@pytest.fixture
def plugin() -> MagiPlugin:
    """Return a fresh :class:`MagiPlugin` instance for each test."""
    return MagiPlugin()
