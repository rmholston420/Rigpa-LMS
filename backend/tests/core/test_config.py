"""Unit tests for rigpa_lms.core.config — Settings validation and helpers."""
from __future__ import annotations

import pytest

from rigpa_lms.core.config import Settings


class TestSettings:
    def test_default_env_is_not_production(self):
        s = Settings(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="test-secret-key-32-chars-minimum!!",
        )
        assert not s.is_production

    def test_production_flag(self):
        s = Settings(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="test-secret-key-32-chars-minimum!!",
            rigpa_env="production",
        )
        assert s.is_production

    def test_jwt_algorithm_default(self):
        s = Settings(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="test-secret-key-32-chars-minimum!!",
        )
        assert s.jwt_algorithm in ("HS256", "RS256")

    def test_access_token_expire_minutes_positive(self):
        s = Settings(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="test-secret-key-32-chars-minimum!!",
        )
        assert s.access_token_expire_minutes > 0
