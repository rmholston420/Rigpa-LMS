"""Per-plugin settings scaffold.

Env prefix convention: ``RIGPA_PLUGIN_<NAME>_*``. Rename the prefix when
forking the scaffold (e.g. ``RIGPA_PLUGIN_KNOWSYS_*`` for the Knowsys plugin).

Uses Pydantic v2 + pydantic-settings per ADR-025.
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ScaffoldSettings(BaseSettings):
    """Environment-driven settings for the scaffold plugin.

    Real plugins add domain-specific fields here (vault paths, upload
    limits, MCP port, feature flags). Keep the model ``extra="forbid"``
    to fail fast on typos (ADR-025).
    """

    model_config = SettingsConfigDict(
        env_prefix="RIGPA_PLUGIN_SCAFFOLD_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="forbid",
        frozen=True,
    )

    enabled: bool = Field(
        default=True,
        description="Master enable switch for the plugin.",
    )
