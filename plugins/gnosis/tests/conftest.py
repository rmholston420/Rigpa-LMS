"""Shared fixtures for the Gnosis plugin test suite."""

from __future__ import annotations

import pytest
from rigpa_gnosis.plugin import GnosisPlugin


@pytest.fixture
def plugin() -> GnosisPlugin:
    """Return a fresh :class:`GnosisPlugin` instance for each test."""
    return GnosisPlugin()
