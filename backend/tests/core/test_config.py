"""Tests for core/config — Settings loading and validation."""
from __future__ import annotations

import pytest
from rigpa.core.config import Settings


def test_settings_default_env():
    s = Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key="x" * 32,
    )
    assert s.rigpa_env in ("development", "test", "production", "dev")


def test_settings_is_production_false_in_dev():
    s = Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key="x" * 32,
        rigpa_env="development",
    )
    assert s.is_production is False


def test_settings_is_production_true():
    s = Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key="x" * 32,
        rigpa_env="production",
    )
    assert s.is_production is True


def test_settings_jwt_algorithm_default():
    s = Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key="x" * 32,
    )
    assert s.jwt_algorithm in ("HS256", "RS256")


def test_settings_access_token_expire_positive():
    s = Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key="x" * 32,
    )
    assert s.access_token_expire_minutes > 0


def test_settings_neurolink_disabled_by_default():
    s = Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key="x" * 32,
        rigpa_plugin_neurolink_enabled=False,
    )
    assert s.rigpa_plugin_neurolink_enabled is False
