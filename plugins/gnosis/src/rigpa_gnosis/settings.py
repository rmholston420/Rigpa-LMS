"""Environment-driven settings for the Gnosis plugin.

Env prefix: ``RIGPA_PLUGIN_GNOSIS_*``. Uses Pydantic v2 +
pydantic-settings per ADR-025. Slice 4.1 only exposes an ``enabled``
switch; Slice 4.2 will add model paths, ColBERT gate flag, and MCP
port. All fields keep ``extra="forbid"`` so typos fail fast.
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class GnosisSettings(BaseSettings):
    """Environment-driven settings for the Gnosis embedding plugin.

    Slice 4.2 will add:

    - ``dense_model: str = "bge-base-en-v1.5"`` (768-dim)
    - ``colbert_model: str = "colbert-v2"`` (128-dim tokens)
    - ``phase_4_live_model: bool = False`` gate for lazy download
    - ``mcp_port: int = 8012`` (no conflict with Knowsys 8011)
    """

    model_config = SettingsConfigDict(
        env_prefix="RIGPA_PLUGIN_GNOSIS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="forbid",
        frozen=True,
    )

    enabled: bool = Field(
        default=True,
        description="Master enable switch for the Gnosis plugin.",
    )
