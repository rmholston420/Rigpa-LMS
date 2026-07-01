"""Regression tests for ``KnowsysSettings`` env handling.

Slice 2.10 hotfix (2026-07-01):
    The initial Slice 2.1 config declared ``env_file=\".env\"`` alongside
    ``env_prefix=\"RIGPA_PLUGIN_KNOWSYS_\"`` and ``extra=\"forbid\"``. That
    combination is unsafe in production: pydantic-settings loads every key
    from the dotenv file into a case-insensitive namespace *before* applying
    ``env_prefix``, so non-prefixed keys shared with the kernel (``RIGPA_ENV``,
    ``SECRET_KEY``, ``DATABASE_URL``, \u2026) hit ``extra=\"forbid\"`` and
    ``KnowsysSettings()`` raises ``ValidationError`` at construction time.

    Slice 2.10's seed CLI is the first plugin code path that instantiates
    ``KnowsysSettings()`` in a shell where the kernel's ``.env`` has been
    sourced, which is how the defect surfaced. The fix removes ``env_file``
    from the plugin ``SettingsConfigDict`` \u2014 kernel bootstrap loads
    ``.env`` into the process environment, and ``env_prefix`` then filters
    real OS env vars correctly.

These tests lock in the fix so the failure mode cannot silently return.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from rigpa_knowsys.settings import DEFAULT_MAX_UPLOAD_BYTES, KnowsysSettings

if TYPE_CHECKING:
    from pathlib import Path


def test_construction_ignores_unrelated_kernel_env_vars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The kernel's ``.env`` keys must not trip ``extra='forbid'``."""
    # Every one of these lives in the kernel's ``.env.template`` today.
    # Before the fix, ``KnowsysSettings()`` raised a 21-field ValidationError
    # complaining that each was an "extra input".
    for key, value in {
        "RIGPA_ENV": "development",
        "SECRET_KEY": "not-a-real-secret",
        "JWT_ALGORITHM": "HS256",
        "ACCESS_TOKEN_EXPIRE_MINUTES": "60",
        "DATABASE_URL": "postgresql+asyncpg://x:y@127.0.0.1:5433/z",
        "POSTGRES_PASSWORD": "not-a-real-password",
        "QDRANT_URL": "http://127.0.0.1:6333",
        "REDIS_URL": "redis://127.0.0.1:6379",
        "OLLAMA_BASE_URL": "http://127.0.0.1:11434",
        "RIGPA_PLUGIN_NEUROLINK_ENABLED": "false",  # different plugin's prefix
    }.items():
        monkeypatch.setenv(key, value)

    settings = KnowsysSettings()

    # Defaults survive intact \u2014 the extra keys were correctly ignored.
    assert settings.enabled is True
    assert settings.max_upload_bytes == DEFAULT_MAX_UPLOAD_BYTES
    assert settings.virusscan_enabled is False


def test_construction_still_reads_prefixed_env_vars(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Prefixed env vars must still override the field defaults."""
    override = tmp_path / "custom-vault"
    monkeypatch.setenv("RIGPA_PLUGIN_KNOWSYS_ENABLED", "false")
    monkeypatch.setenv("RIGPA_PLUGIN_KNOWSYS_MAX_UPLOAD_BYTES", "1024")
    monkeypatch.setenv("RIGPA_PLUGIN_KNOWSYS_VAULT_PATH", str(override))

    settings = KnowsysSettings()

    assert settings.enabled is False
    assert settings.max_upload_bytes == 1024
    assert settings.vault_path == override


def test_construction_rejects_extra_kwargs_at_call_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``extra='forbid'`` must still reject unknown kwargs passed to __init__.

    Note: pydantic-settings does NOT validate arbitrary prefixed OS env vars
    against the model \u2014 it only reads the ones matching declared fields.
    So a typo in a ``RIGPA_PLUGIN_KNOWSYS_*`` env var is silently ignored
    (documented pydantic-settings behaviour). ``extra='forbid'`` still
    catches direct construction typos, which is what this test asserts.
    """
    with pytest.raises(Exception) as excinfo:  # pydantic ValidationError
        KnowsysSettings(enabeld=False)  # type: ignore[call-arg]  # noqa: PGH003

    assert "enabeld" in str(excinfo.value).lower()
