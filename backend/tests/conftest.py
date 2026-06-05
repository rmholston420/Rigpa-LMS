"""
backend/tests/conftest.py
─────────────────────────
Top-level pytest configuration. Sets asyncio mode and ensures
the SQLite override is active for all integration tests.
"""
import pytest


# asyncio_mode = "auto" is set in pyproject.toml [tool.pytest.ini_options]
# This file exists as the root conftest anchor for pytest discovery.
