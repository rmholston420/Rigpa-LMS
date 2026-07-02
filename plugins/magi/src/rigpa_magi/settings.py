"""Environment-driven settings for the Magi plugin.

Env prefix: ``RIGPA_PLUGIN_MAGI_*``. Uses Pydantic v2 + pydantic-settings
per ADR-025. All fields keep ``extra="forbid"`` so typos fail fast.

``env_file`` is intentionally NOT set here (mirrors the Gnosis/Knowsys
pattern): pydantic-settings loads every key from a dotenv file into a
case-insensitive namespace and only THEN applies ``env_prefix`` — which
means non-prefixed kernel keys like ``RIGPA_ENV`` or ``SECRET_KEY`` would
trip ``extra="forbid"`` at construction time. Kernel bootstrap (or the
developer's shell) loads ``.env`` into the process environment; plugin
settings then read only real OS env vars, which ``env_prefix`` filters
correctly.
"""

from __future__ import annotations

from pathlib import Path  # noqa: TC003 — runtime import: pydantic resolves the field annotation

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class MagiSettings(BaseSettings):
    """Environment-driven settings for the Magi council plugin.

    Slice 5.1 declares the field surface only; the councillor council
    orchestrator (Slice 5.2+) reads these values. Defaults are chosen so
    the plugin loads with no environment configured.
    """

    model_config = SettingsConfigDict(
        env_prefix="RIGPA_PLUGIN_MAGI_",
        extra="forbid",
        frozen=True,
    )

    enabled: bool = Field(
        default=True,
        description="Master enable switch for the Magi plugin.",
    )

    max_councillors: int = Field(
        default=9,
        description="Maximum number of councillors that may sit on a council.",
    )

    default_resolution_strategy: str = Field(
        default="MAJORITY",
        description="Default strategy for resolving a council's councillor votes.",
    )

    council_rate_limit_per_day: int = Field(
        default=200,
        description="Maximum number of council invocations permitted per day.",
    )

    first_token_p50_ms: int = Field(
        default=800,
        description="Target p50 latency to first token for a council response, in ms.",
    )

    first_token_p99_ms: int = Field(
        default=3000,
        description="Target p99 latency to first token for a council response, in ms.",
    )

    attention_proxy_max_messages_per_30m: int = Field(
        default=20,
        description="Attention-proxy cap on messages accepted per 30-minute window.",
    )

    high_confidence_threshold: float = Field(
        default=0.75,
        ge=0,
        le=1,
        description=(
            "Confidence bar (>=) for the FIRST_HIGH_CONFIDENCE resolution "
            "strategy; feeds resolution.resolve() (Slice 5.4)."
        ),
    )

    per_councillor_timeout_s: float = Field(
        default=30.0,
        gt=0,
        description=(
            "Per-councillor wall-clock timeout (seconds) for a single LLM "
            "call during council fan-out (Slice 5.5). A councillor that "
            "exceeds it is treated as an abstain, not a council failure."
        ),
    )

    max_concurrency: int = Field(
        default=8,
        ge=1,
        description=(
            "Maximum number of councillor LLM calls dispatched concurrently "
            "during a single council fan-out (Slice 5.5). Bounds the "
            "asyncio.Semaphore that gates the fan-out TaskGroup."
        ),
    )

    constitution_path: Path | None = Field(
        default=None,
        description=(
            "Override path to the S5 constitution source (IDENTITY.toml) read "
            "by the Slice 5.8 PolicyCache. When unset the cache resolves the "
            "repo-root IDENTITY.toml. Env: RIGPA_PLUGIN_MAGI_CONSTITUTION_PATH."
        ),
    )
