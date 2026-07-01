"""Shared fixtures for the Knowsys plugin test suite.

Also ensures the repo root is on ``sys.path`` so tests under this
directory can import the top-level ``mcp_servers/`` package regardless
of whether pytest is invoked from the repo root or from
``plugins/knowsys/``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# ``plugins/knowsys/tests/conftest.py`` → parents[3] is the repo root.
# Insert only if missing so we never clobber an operator-set order.
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from rigpa_knowsys.plugin import KnowsysPlugin  # noqa: E402  — must follow sys.path fixup.


@pytest.fixture
def plugin() -> KnowsysPlugin:
    """Return a fresh :class:`KnowsysPlugin` instance for each test."""
    return KnowsysPlugin()
