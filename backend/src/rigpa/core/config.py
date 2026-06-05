"""
rigpa.core.config
──────────────────
Pydantic-settings singleton. Every value in the application comes from here.
Never read os.environ directly in domain or API code.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ──────────────────────────────────────────────────────────
    rigpa_env: Literal["development", "staging", "production"] = "development"
    secret_key: str = "CHANGEME_run_configure_sh"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    rigpa_cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # ── Databases ─────────────────────────────────────────────────────────────
    database_url: str = (
        "postgresql+asyncpg://rigpa:rigpa@127.0.0.1:5432/rigpa?ssl=disable"
    )
    qdrant_url: str = "http://127.0.0.1:6333"
    neo4j_uri: str = "bolt://127.0.0.1:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "CHANGEME"
    redis_url: str = "redis://127.0.0.1:6379"

    # ── LLM ──────────────────────────────────────────────────────────────────
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_default_model: str = "llama3.2:3b"
    ollama_gpu: int = 0

    # ── Neurolink plugin ─────────────────────────────────────────────────────
    rigpa_plugin_neurolink_enabled: bool = False
    rigpa_plugin_neurolink_hardware: bool = False
    rigpa_plugin_neurolink_device: str = "muse_s"
    rigpa_plugin_neurolink_connection: str = "ble"

    # ── Derived helpers ───────────────────────────────────────────────────────

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.rigpa_cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.rigpa_env == "production"

    @property
    def is_development(self) -> bool:
        return self.rigpa_env == "development"

    @property
    def sqlite_test_url(self) -> str:
        """In-memory SQLite URL for test isolation."""
        return "sqlite+aiosqlite:///:memory:"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


# Process-level singleton — import this everywhere.
settings: Settings = get_settings()
