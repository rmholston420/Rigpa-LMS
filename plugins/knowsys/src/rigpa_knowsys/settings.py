"""Per-plugin settings for Knowsys.

Env prefix: ``RIGPA_PLUGIN_KNOWSYS_*``. Uses Pydantic v2 + pydantic-settings
per ADR-025. Slice 2.1 exposed only the master enable switch; Slice 2.4
adds the ingest gate settings; downstream slices add vault paths (ADR-035),
embedding-model IDs (ADR-036), and FSRS tuning (ADR-018).
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# 50 MiB — matches Slice 2.4 spec line 307. Kept as a module constant so
# tests and services can reference the ceiling without depending on env.
DEFAULT_MAX_UPLOAD_BYTES: int = 50 * 1024 * 1024

# Default vault root — under the user's home so single-user installs work
# without extra config. Override via ``RIGPA_PLUGIN_KNOWSYS_VAULT_PATH`` (ADR-035).
DEFAULT_VAULT_PATH: Path = Path.home() / ".rigpa" / "knowsys" / "vault"


class KnowsysSettings(BaseSettings):
    """Environment-driven settings for the Knowsys plugin.

    ``extra="forbid"`` fails fast on typos (ADR-025). ``frozen=True`` keeps
    settings immutable after construction so plugin code cannot mutate
    configuration at runtime.

    ``env_file`` is intentionally NOT set here: pydantic-settings loads every
    key from a dotenv file into a case-insensitive namespace and only THEN
    applies ``env_prefix`` — which means non-prefixed keys like ``RIGPA_ENV``
    or ``SECRET_KEY`` (both live in the kernel's ``.env``) trip
    ``extra="forbid"`` at construction time. Kernel bootstrap (or the
    developer's shell) is responsible for loading ``.env`` into the process
    environment; plugin settings then read only real OS env vars, which
    ``env_prefix`` filters correctly.
    """

    model_config = SettingsConfigDict(
        env_prefix="RIGPA_PLUGIN_KNOWSYS_",
        extra="forbid",
        frozen=True,
    )

    enabled: bool = Field(
        default=True,
        description="Master enable switch for the Knowsys plugin.",
    )
    max_upload_bytes: int = Field(
        default=DEFAULT_MAX_UPLOAD_BYTES,
        ge=1,
        description=(
            "Maximum accepted multipart upload size in bytes. Enforced at "
            "the ingest router (413 when exceeded). Default 50 MiB."
        ),
    )
    virusscan_enabled: bool = Field(
        default=False,
        description=(
            "Enable the virus-scan hook. Slice 2.4 has no real scanner "
            "wired, so setting this to True causes ingest to FAIL every "
            "upload. Intended for later slices with ClamAV integration."
        ),
    )
    vault_path: Path = Field(
        default=DEFAULT_VAULT_PATH,
        description=(
            "Root directory for the PARA-organised note vault (ADR-035). "
            "Slice 2.10 seeds the six PARA folders under this path; downstream "
            "slices materialise Note rows to files inside it."
        ),
    )
