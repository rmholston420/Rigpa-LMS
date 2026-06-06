"""
rigpa.main — FastAPI application factory.

Entry point for uvicorn:
    uv run uvicorn rigpa.main:app --reload --port 8000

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

from rigpa.api.v1.router import v1_router
from rigpa.core.auth.middleware import JWTMiddleware
from rigpa.core.config import settings
from rigpa.core.database import close_engine
from rigpa.core.events.bus import get_event_bus
from rigpa.core.events.types import APP_STARTED, APP_STOPPING
from rigpa.core.health import router as health_router
from rigpa.core.llm import close_ollama_client
from rigpa.core.logging import configure_logging
from rigpa.core.neo4j import close_neo4j_driver
from rigpa.core.qdrant import close_qdrant_client
from rigpa.core.redis import close_redis
from rigpa.plugins.loader import discover_plugins, setup_plugins, teardown_plugins
from rigpa.plugins.registry import PluginRegistry

log = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan — startup then shutdown."""
    # ── Startup ──────────────────────────────────────────────────────────────────────────
    configure_logging(json_logs=settings.is_production)
    log.info("rigpa_starting", env=settings.rigpa_env)

    # ── Plugin lifecycle ──────────────────────────────────────────────────────────────
    registry = PluginRegistry()
    discover_plugins(registry)          # load entry points, never raises
    await setup_plugins(registry, app)  # call plugin.setup(app) for each
    app.state.plugin_registry = registry

    # ── Publish startup event ────────────────────────────────────────────────────────
    bus = get_event_bus()
    await bus.publish(APP_STARTED, {"env": settings.rigpa_env})

    log.info(
        "rigpa_started",
        env=settings.rigpa_env,
        plugins=registry.names(),
    )

    yield

    # ── Shutdown ───────────────────────────────────────────────────────────────────────
    log.info("rigpa_stopping")
    await bus.publish(APP_STOPPING, {})

    # Tear down plugins in LIFO order before closing shared connections
    await teardown_plugins(registry)

    # Close connections in reverse dependency order
    await close_redis()
    await close_neo4j_driver()
    await close_qdrant_client()
    await close_ollama_client()
    await close_engine()

    log.info("rigpa_stopped")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="Rigpa",
        version="3.0.0",
        description="Contemplative practice platform — rigpa-v3",
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        openapi_url="/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )

    # ── Middleware (outermost → innermost = last added → first executed) ───
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.rigpa_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(JWTMiddleware)

    # ── Routers ───────────────────────────────────────────────────────────────────────
    app.include_router(health_router)
    app.include_router(v1_router, prefix="/api/v1")

    return app


# Module-level app instance consumed by uvicorn
app: FastAPI = create_app()
