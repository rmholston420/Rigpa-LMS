"""MagiSettings env-var tests for the Magi plugin.

Verifies the ``RIGPA_PLUGIN_MAGI_*`` env prefix and the Slice 5.1 default
field surface (ADR-025). Mirrors the Knowsys ``test_settings.py`` pattern.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rigpa_magi.settings import MagiSettings

if TYPE_CHECKING:
    import pytest


def test_defaults_when_no_env() -> None:
    """All Slice 5.1 fields fall back to their documented defaults."""
    settings = MagiSettings()
    assert settings.enabled is True
    assert settings.max_councillors == 9
    assert settings.default_resolution_strategy == "MAJORITY"
    assert settings.council_rate_limit_per_day == 200
    assert settings.first_token_p50_ms == 800
    assert settings.first_token_p99_ms == 3000
    assert settings.attention_proxy_max_messages_per_30m == 20
    assert settings.high_confidence_threshold == 0.75
    assert settings.per_councillor_timeout_s == 30.0
    assert settings.max_concurrency == 8


def test_reads_prefixed_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings read ``RIGPA_PLUGIN_MAGI_*`` env vars, overriding defaults."""
    monkeypatch.setenv("RIGPA_PLUGIN_MAGI_ENABLED", "false")
    monkeypatch.setenv("RIGPA_PLUGIN_MAGI_MAX_COUNCILLORS", "5")
    monkeypatch.setenv("RIGPA_PLUGIN_MAGI_DEFAULT_RESOLUTION_STRATEGY", "CONSENSUS")
    monkeypatch.setenv("RIGPA_PLUGIN_MAGI_COUNCIL_RATE_LIMIT_PER_DAY", "50")
    monkeypatch.setenv("RIGPA_PLUGIN_MAGI_FIRST_TOKEN_P50_MS", "400")
    monkeypatch.setenv("RIGPA_PLUGIN_MAGI_FIRST_TOKEN_P99_MS", "1500")
    monkeypatch.setenv("RIGPA_PLUGIN_MAGI_ATTENTION_PROXY_MAX_MESSAGES_PER_30M", "10")
    monkeypatch.setenv("RIGPA_PLUGIN_MAGI_HIGH_CONFIDENCE_THRESHOLD", "0.9")
    monkeypatch.setenv("RIGPA_PLUGIN_MAGI_PER_COUNCILLOR_TIMEOUT_S", "12.5")
    monkeypatch.setenv("RIGPA_PLUGIN_MAGI_MAX_CONCURRENCY", "3")

    settings = MagiSettings()

    assert settings.enabled is False
    assert settings.max_councillors == 5
    assert settings.default_resolution_strategy == "CONSENSUS"
    assert settings.council_rate_limit_per_day == 50
    assert settings.first_token_p50_ms == 400
    assert settings.first_token_p99_ms == 1500
    assert settings.attention_proxy_max_messages_per_30m == 10
    assert settings.high_confidence_threshold == 0.9
    assert settings.per_councillor_timeout_s == 12.5
    assert settings.max_concurrency == 3


def test_unprefixed_env_var_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only ``RIGPA_PLUGIN_MAGI_*`` keys are read; bare keys are ignored."""
    monkeypatch.setenv("MAX_COUNCILLORS", "999")
    settings = MagiSettings()
    assert settings.max_councillors == 9
