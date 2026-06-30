"""Tests for ``rigpa.core.secrets`` (Group I - Slice 1.I1)."""

from __future__ import annotations

from pathlib import Path

import pyrage
import pytest
import yaml
from pydantic import SecretStr

from rigpa.core import secrets as secrets_mod
from rigpa.core.secrets import SecretSettings, load_secrets

pytestmark = pytest.mark.phase1


# Helpers ----------------------------------------------------------------


def _make_age_pair(tmp_path: Path) -> tuple[Path, pyrage.x25519.Recipient]:
    """Create an age identity file in *tmp_path*; return (path, recipient)."""
    identity = pyrage.x25519.Identity.generate()
    recipient = identity.to_public()
    identity_path = tmp_path / "id.txt"
    identity_path.write_text(str(identity))
    return identity_path, recipient


def _encrypt_yaml(
    tmp_path: Path, recipient: pyrage.x25519.Recipient, payload: dict[str, object]
) -> Path:
    """Encrypt *payload* as YAML to ``secrets.age`` under *tmp_path*."""
    raw = yaml.safe_dump(payload).encode("utf-8")
    enc = pyrage.encrypt(raw, [recipient])
    out = tmp_path / "secrets.age"
    out.write_bytes(enc)
    return out


# SecretSettings model ---------------------------------------------------


def test_secret_settings_redacts_repr() -> None:
    s = SecretSettings(
        jwt_secret=SecretStr("super-secret-value"),
        constitution_ed25519_private_key_pem=SecretStr("priv-pem"),
    )
    rendered = repr(s)
    assert "super-secret-value" not in rendered
    assert "priv-pem" not in rendered


def test_secret_settings_is_frozen() -> None:
    s = SecretSettings(
        jwt_secret=SecretStr("a"),
        constitution_ed25519_private_key_pem=SecretStr("b"),
    )
    with pytest.raises(Exception):
        s.jwt_secret = SecretStr("c")  # type: ignore[misc]


def test_secret_settings_forbids_extra_fields() -> None:
    with pytest.raises(Exception):
        SecretSettings.model_validate(
            {
                "jwt_secret": "a",
                "constitution_ed25519_private_key_pem": "b",
                "unexpected_field": "boom",
            }
        )


# load_secrets() ---------------------------------------------------------


def test_load_secrets_happy_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    identity_path, recipient = _make_age_pair(tmp_path)
    secrets_path = _encrypt_yaml(
        tmp_path,
        recipient,
        {
            "jwt_secret": "jwt-xyz",
            "constitution_ed25519_private_key_pem": "----PRIV----",
            "litellm_api_key": "lite",
            "mcp_token_salt": "salt",
        },
    )
    monkeypatch.setenv("RIGPA_AGE_IDENTITY_PATH", str(identity_path))
    result = load_secrets(secrets_path=secrets_path)
    assert isinstance(result, SecretSettings)
    assert result.jwt_secret.get_secret_value() == "jwt-xyz"
    assert result.litellm_api_key.get_secret_value() == "lite"
    assert result.mcp_token_salt.get_secret_value() == "salt"


def test_load_secrets_explicit_identity_overrides_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    identity_path, recipient = _make_age_pair(tmp_path)
    secrets_path = _encrypt_yaml(
        tmp_path,
        recipient,
        {
            "jwt_secret": "ovr",
            "constitution_ed25519_private_key_pem": "----PRIV----",
        },
    )
    # Point env at a bogus file -- explicit override should win.
    monkeypatch.setenv("RIGPA_AGE_IDENTITY_PATH", str(tmp_path / "nonexistent"))
    result = load_secrets(secrets_path=secrets_path, identity_path=identity_path)
    assert result.jwt_secret.get_secret_value() == "ovr"


def test_load_secrets_missing_identity_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("RIGPA_AGE_IDENTITY_PATH", raising=False)
    with pytest.raises(EnvironmentError):
        load_secrets(secrets_path=tmp_path / "anything.age")


def test_load_secrets_env_points_to_missing_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RIGPA_AGE_IDENTITY_PATH", str(tmp_path / "nope.txt"))
    with pytest.raises(EnvironmentError):
        load_secrets(secrets_path=tmp_path / "anything.age")


def test_load_secrets_missing_payload_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    identity_path, _ = _make_age_pair(tmp_path)
    monkeypatch.setenv("RIGPA_AGE_IDENTITY_PATH", str(identity_path))
    with pytest.raises(FileNotFoundError):
        load_secrets(secrets_path=tmp_path / "secrets.age")


def test_load_secrets_rejects_unknown_field(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    identity_path, recipient = _make_age_pair(tmp_path)
    secrets_path = _encrypt_yaml(
        tmp_path,
        recipient,
        {
            "jwt_secret": "a",
            "constitution_ed25519_private_key_pem": "b",
            "rogue_field": "boom",
        },
    )
    monkeypatch.setenv("RIGPA_AGE_IDENTITY_PATH", str(identity_path))
    with pytest.raises(Exception):
        load_secrets(secrets_path=secrets_path)


def test_default_constants_are_stable() -> None:
    assert secrets_mod._IDENTITY_ENV_VAR == "RIGPA_AGE_IDENTITY_PATH"
    assert secrets_mod._DEFAULT_SECRETS_PATH == Path("infra/secrets/secrets.age")
