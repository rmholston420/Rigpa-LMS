"""Shared fixtures for the Knowsys plugin test suite."""

from __future__ import annotations

import pytest
from rigpa_knowsys.plugin import KnowsysPlugin


@pytest.fixture
def plugin() -> KnowsysPlugin:
    """Return a fresh :class:`KnowsysPlugin` instance for each test."""
    return KnowsysPlugin()
