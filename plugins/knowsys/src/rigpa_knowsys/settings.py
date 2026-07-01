"""Per-plugin settings for Knowsys.

Env prefix: ``RIGPA_PLUGIN_KNOWSYS_*``. Uses Pydantic v2 + pydantic-settings
per ADR-025. Slice 2.1 exposes only the master enable switch; downstream
slices add vault paths (ADR-035), embedding-model IDs (ADR-036), and
FSRS tuning (ADR-018).
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class KnowsysSettings(BaseSettings):
    """Environment-driven settings for the Knowsys plugin.

    ``extra="forbid"`` fails fast on typos (ADR-025). ``frozen=True`` keeps
    settings immutable after construction so plugin code cannot mutate
    configuration at runtime.
    """

    model_config = SettingsConfigDict(
        env_prefix="RIGPA_PLUGIN_KNOWSYS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="forbid",
        frozen=True,
    )

    enabled: bool = Field(
        default=True,
        description="Master enable switch for the Knowsys plugin.",
    )
