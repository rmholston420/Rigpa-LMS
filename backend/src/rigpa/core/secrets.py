"""age-encrypted secrets loader (ADR-012).

This module is the single read-side for runtime secrets. Domain code never
reads ``os.environ`` directly for credentials; it reads :class:`SecretSettings`
returned by :func:`load_secrets`. The only environment variable consulted
here is ``RIGPA_AGE_IDENTITY_PATH``, which points to the operator's age
identity file used to decrypt ``infra/secrets/secrets.age``.

The decrypted payload is a YAML mapping. Fields land in
:class:`SecretSettings` (Pydantic v2), each wrapped in ``SecretStr`` so that
accidental ``repr()`` or log lines never reveal the value.

References:
    - ADR-012 (age-encrypted secrets)
    - Phase 1 / Group I / Slice 1.I1
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pyrage
import yaml
from pydantic import BaseModel, ConfigDict, SecretStr

_DEFAULT_SECRETS_PATH = Path("infra/secrets/secrets.age")
_IDENTITY_ENV_VAR = "RIGPA_AGE_IDENTITY_PATH"


class SecretSettings(BaseModel):
    """Decrypted runtime secrets, held in memory only.

    All fields are wrapped in :class:`pydantic.SecretStr`; calling
    ``model_dump()`` on this object intentionally redacts every value.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    jwt_secret: SecretStr
    constitution_ed25519_private_key_pem: SecretStr
    litellm_api_key: SecretStr = SecretStr("")
    mcp_token_salt: SecretStr = SecretStr("")


def _resolve_identity_path(identity_path: Path | None) -> Path:
    """Resolve the age identity path with env-var fallback.

    Args:
        identity_path: Explicit override; takes precedence when supplied.

    Returns:
        Existing, readable identity file path.

    Raises:
        EnvironmentError: If neither *identity_path* nor the env var resolves
            to an existing file.
    """
    if identity_path is not None:
        if not identity_path.exists():
            raise EnvironmentError(f"Provided age identity path does not exist: {identity_path}")
        return identity_path
    env_value = os.environ.get(_IDENTITY_ENV_VAR, "")
    if not env_value:
        raise EnvironmentError(
            f"{_IDENTITY_ENV_VAR} must be set or identity_path must be passed; " "see ADR-012."
        )
    candidate = Path(env_value)
    if not candidate.exists():
        raise EnvironmentError(f"{_IDENTITY_ENV_VAR} points to non-existent file: {candidate}")
    return candidate


def load_secrets(
    secrets_path: Path | None = None,
    identity_path: Path | None = None,
) -> SecretSettings:
    """Decrypt ``secrets.age`` and return a populated :class:`SecretSettings`.

    Args:
        secrets_path: Override path to the age-encrypted YAML payload.
            Defaults to ``infra/secrets/secrets.age``.
        identity_path: Override path to the age identity file. When omitted,
            the ``RIGPA_AGE_IDENTITY_PATH`` environment variable is consulted.

    Returns:
        :class:`SecretSettings` populated from the decrypted YAML mapping.

    Raises:
        EnvironmentError: If no identity path is available or the file is missing.
        FileNotFoundError: If *secrets_path* does not exist.
        ValueError: If the decrypted payload does not parse to a YAML mapping.
    """
    identity_file = _resolve_identity_path(identity_path)
    target_secrets = secrets_path if secrets_path is not None else _DEFAULT_SECRETS_PATH
    if not target_secrets.exists():
        raise FileNotFoundError(f"secrets.age not found at {target_secrets}")

    identity = pyrage.x25519.Identity.from_str(identity_file.read_text(encoding="utf-8").strip())
    decrypted_bytes = pyrage.decrypt(target_secrets.read_bytes(), [identity])
    raw: Any = yaml.safe_load(decrypted_bytes.decode("utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(
            f"Decrypted secrets payload did not parse to a YAML mapping; "
            f"got {type(raw).__name__}"
        )
    return SecretSettings.model_validate(raw)


__all__ = ["SecretSettings", "load_secrets"]
