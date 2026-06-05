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
from importlib.metadata import entry_points
from typing import AsyncGenerator

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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

log = structlog.get_logger(__name__)


def _load_plugins() -> dict[str, object]:
    """
    Discover plugins registered under the ``rigpa.plugins`` entry-point group.
    Returns a registry dict keyed by entry-point name.
    """
    registry: dict[str, object] = {}
    eps = entry_points(group="rigpa.plugins")
    for ep in eps:
        try:
            plugin_cls = ep.load()
            instance = plugin_cls()
            registry[ep.name] = instance
            log.info("plugin_loaded", name=ep.name)
        except Exception as exc:  # noqa: BLE001
            log.error("plugin_load_failed", name=ep.name, error=str(exc))
    return registry


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan — startup then shutdown."""
    # ── Startup ────────────────────────────────────────────────────────────
    configure_logging(json_logs=settings.is_production)
    log.info("rigpa_starting", env=settings.rigpa_env)

    # Plugin discovery
    app.state.plugin_registry = _load_plugins()

    # Publish startup event
    bus = get_event_bus()
    await bus.publish(APP_STARTED, {"env": settings.rigpa_env})

    log.info(
        "rigpa_started",
        env=settings.rigpa_env,
        plugins=list(app.state.plugin_registry.keys()),
    )

    yield

    # ── Shutdown ───────────────────────────────────────────────────────────
    log.info("rigpa_stopping")
    await bus.publish(APP_STOPPING, {})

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

    # ── Routers ────────────────────────────────────────────────────────────
    app.include_router(health_router)
    # Domain routers are added here as layers are built, e.g.:
    # app.include_router(auth_router, prefix="/api/v1")

    return app


# Module-level app instance consumed by uvicorn
app: FastAPI = create_app()
