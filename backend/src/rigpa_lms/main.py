"""
rigpa_lms.main — FastAPI application factory.

Entry point for uvicorn:
    uv run uvicorn rigpa_lms.main:app --reload --port 8000

The module exposes ``app`` at module level for uvicorn, but all wiring
happens inside ``create_app()`` so the factory can be called independently
by tests.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Register ALL ORM models before any session is opened so SQLAlchemy can
# resolve foreign-key references (e.g. goals.user_id → users.id) in both
# the request lifecycle and background tasks.
import rigpa_lms.db.models  # noqa: F401

from rigpa_lms.api.v1.router import v1_router
from rigpa_lms.core.auth.middleware import JWTMiddleware
from rigpa_lms.core.config import settings
from rigpa_lms.core.database import close_engine
from rigpa_lms.core.events.bus import get_event_bus
from rigpa_lms.core.events.types import APP_STARTED, APP_STOPPING
from rigpa_lms.core.health import router as health_router
from rigpa_lms.core.llm import close_ollama_client
from rigpa_lms.core.logging import configure_logging
from rigpa_lms.core.neo4j import close_neo4j_driver
from rigpa_lms.core.qdrant import close_qdrant_client
from rigpa_lms.core.redis import close_redis
from rigpa_lms.plugins.loader import discover_plugins, setup_plugins, teardown_plugins
from rigpa_lms.plugins.registry import PluginRegistry

log = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan — startup then shutdown."""
    # ── Startup ──────────────────────────────────────────────────────────────
    configure_logging(json_logs=settings.is_production)
    log.info("rigpa_starting", env=settings.rigpa_env)

    # ── Plugin lifecycle ──────────────────────────────────────────────────
    registry = PluginRegistry()
    discover_plugins(registry)
    await setup_plugins(registry, app)
    app.state.plugin_registry = registry

    bus = get_event_bus()
    await bus.publish(APP_STARTED, {"env": settings.rigpa_env})

    log.info("rigpa_started", env=settings.rigpa_env, plugins=registry.names())

    yield

    # ── Shutdown ────────────────────────────────────────────────────────────
    log.info("rigpa_stopping")
    await bus.publish(APP_STOPPING, {})
    await teardown_plugins(registry)
    await close_redis()
    await close_neo4j_driver()
    await close_qdrant_client()
    await close_ollama_client()
    await close_engine()
    log.info("rigpa_stopped")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application.

    CORS hardening
    ──────────────
    In development  → allow origins from settings.rigpa_cors_origins
                      (defaults to ["http://localhost:5173"]).
    In production   → allow ONLY the explicit list from settings.
                      ["*"] is NEVER permitted in production.

    The wildcard ["*"] is rejected at startup in production mode to
    prevent accidental misconfiguration.
    """
    cors_origins: list[str] = list(settings.rigpa_cors_origins)

    if settings.is_production:
        # Hard guard: refuse to start if someone accidentally set ["*"] in prod.
        if "*" in cors_origins or cors_origins == ["*"]:
            raise RuntimeError(
                "CORS wildcard ['*'] is not permitted in production. "
                "Set RIGPA_CORS_ORIGINS to explicit allowed origins."
            )
    else:
        # Development convenience — allow localhost variants if list is empty.
        if not cors_origins:
            cors_origins = ["http://localhost:5173", "http://localhost:3000"]

    app = FastAPI(
        title="Rigpa",
        version="3.0.0",
        description="Contemplative practice platform — rigpa-v3",
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        openapi_url="/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )

    # ── Middleware (outermost → innermost = last added → first executed) ────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(JWTMiddleware)

    # ── Routers ──────────────────────────────────────────────────────────────
    app.include_router(health_router)
    app.include_router(v1_router, prefix="/api/v1")

    return app


# Module-level app instance consumed by uvicorn
app: FastAPI = create_app()
