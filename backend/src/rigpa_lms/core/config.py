"""
rigpa_lms.core.config — Pydantic-settings based configuration.

All settings are read from environment variables (or .env file).
Use ``get_settings()`` / ``settings`` everywhere — never read
os.environ directly in application code.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve the .env file relative to this file so it works regardless of CWD.
# config.py lives at backend/src/rigpa/core/config.py
# .env lives at backend/.env  →  four parents up from this file.
_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        extra="ignore",
        case_sensitive=False,
    )

    # ── Application ────────────────────────────────────────────────────────────────────
    rigpa_env: str = "development"
    secret_key: str = "dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    rigpa_cors_origins: list[str] = ["http://localhost:5173"]

    @field_validator("rigpa_cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: Any) -> list[str]:
        """Accept JSON array OR comma-separated string.

        .env can contain either::

            RIGPA_CORS_ORIGINS=["http://localhost:5173","http://localhost:3000"]
            RIGPA_CORS_ORIGINS=http://localhost:5173,http://localhost:3000

        Both are normalised to list[str].
        """
        if isinstance(v, list):
            return v
        if isinstance(v, str):
            v = v.strip()
            if not v:
                return ["http://localhost:5173"]
            if v.startswith("["):
                import json
                return json.loads(v)
            # Comma-separated
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    # ── Databases ───────────────────────────────────────────────────────────────────
    database_url: str = "sqlite+aiosqlite:///./rigpa-dev.db"
    qdrant_url: str = "http://127.0.0.1:6333"
    neo4j_uri: str = "bolt://127.0.0.1:7687"
    neo4j_password: str = "rigpa-dev"
    redis_url: str = "redis://127.0.0.1:6379"

    # ── LLM / Ollama ────────────────────────────────────────────────────────────────
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_default_model: str = "llama3.2:3b"
    ollama_gpu: bool = False

    # ── Integrations (optional — consumed via getattr fallback) ──────────────────────
    searxng_base_url: str = "http://127.0.0.1:8888"
    workspace_dir: str = str(Path.home() / "rigpa-workspaces")

    # ── Neurolink plugin ────────────────────────────────────────────────────────────────
    rigpa_plugin_neurolink_enabled: bool = False
    rigpa_plugin_neurolink_hardware: bool = False
    rigpa_plugin_neurolink_device: str = "muse_s"
    rigpa_plugin_neurolink_connection: str = "ble"

    # ── Convenience properties ──────────────────────────────────────────────────────────
    @property
    def neurolink_enabled(self) -> bool:
        return self.rigpa_plugin_neurolink_enabled

    @property
    def neurolink_hardware(self) -> bool:
        return self.rigpa_plugin_neurolink_hardware

    @property
    def neurolink_device(self) -> str:
        return self.rigpa_plugin_neurolink_device

    @property
    def neurolink_connection(self) -> str:
        return self.rigpa_plugin_neurolink_connection

    @property
    def is_production(self) -> bool:
        return self.rigpa_env == "production"


@lru_cache
def get_settings() -> Settings:
    """Return the singleton Settings instance (cached after first call)."""
    return Settings()


# Module-level singleton — import this everywhere
settings = get_settings()
