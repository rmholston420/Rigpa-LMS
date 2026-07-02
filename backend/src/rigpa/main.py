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

# Register ALL ORM models before any session is opened so SQLAlchemy can
# resolve foreign-key references (e.g. goals.user_id → users.id) in both
# the request lifecycle and background tasks.
import rigpa.db.models  # noqa: F401

from rigpa.api.v1.metrics_router import router as metrics_router
from rigpa.api.v1.router import v1_router
from rigpa.core.auth.middleware import JWTMiddleware
from rigpa.core.config import settings
from rigpa.core.database import close_engine
from rigpa.core.events.bus import get_event_bus
from rigpa.core.events.types import APP_STARTED, APP_STOPPING
from rigpa.core.health import router as health_router
from rigpa.core.identity import load_identity_config
from rigpa.core.llm import close_ollama_client
from rigpa.core.logging import configure_logging
from rigpa.core.neo4j import close_neo4j_driver
from rigpa.core.observability import (
    ObservabilityConfig,
    configure_observability,
    shutdown_observability,
)
from rigpa.core.qdrant import close_qdrant_client
from rigpa.core.redis import close_redis
from rigpa.plugins.embedding_wiring import bind_embedding_provider
from rigpa.plugins.graph_wiring import bind_graph_client
from rigpa.plugins.loader import discover_plugins, setup_plugins, teardown_plugins
from rigpa.plugins.registry import PluginRegistry

log = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan — startup then shutdown."""
    # ── Startup ──────────────────────────────────────────────────────────────
    configure_logging(json_logs=settings.is_production)
    # Observability seam (ADR-013a + ADR-044): structlog correlation keys,
    # OTel tracing/metrics, Prometheus registry. Reads RIGPA_OTEL_* env vars.
    obs_config = ObservabilityConfig.from_env()
    configure_observability(obs_config)
    app.state.observability = obs_config
    log.info("rigpa_starting", env=settings.rigpa_env)

    # ── Identity boot guard (ADR-041) ─────────────────────────────────────
    # Kernel REFUSES to start if IDENTITY.toml is missing or invalid. This
    # must run before any plugin setup so a misconfigured deploy fails fast.
    identity_config = load_identity_config()
    app.state.identity = identity_config
    log.info(
        "rigpa_identity_loaded",
        name=identity_config.identity.name,
        role=identity_config.identity.role,
        default_change_tier=identity_config.governance.default_change_tier,
        schema_version=identity_config.schema_.version,
    )

    # ── Plugin lifecycle ──────────────────────────────────────────────────
    registry = PluginRegistry()
    discover_plugins(registry)
    await setup_plugins(registry, app)
    app.state.plugin_registry = registry

    # ── Slice 4.6: bind the embedding provider into knowsys /search ────────
    # After setup_plugins returns, every plugin's startup() has run, so the
    # embedding-capability provider (gnosis) is live. Register the knowsys
    # dependency override now — this is the only point where BOTH plugins
    # are guaranteed started. Graceful no-op if no provider is present.
    bind_embedding_provider(app, registry)

    # ── Slice C: light up the Layer-2 property graph (ADR-017) ─────────────
    # Register a concrete embedded KuzuGraphClient on app.state.graph_client so
    # knowsys's ingest backlink-resync mirrors its wikilink graph into KuzuDB
    # in addition to Postgres notes_links. Additive-only + defensive: a missing
    # or unhealthy backend is a graceful no-op (knowsys falls back to Noop).
    bind_graph_client(app)

    bus = get_event_bus()
    await bus.publish(APP_STARTED, {"env": settings.rigpa_env})

    log.info("rigpa_started", env=settings.rigpa_env, plugins=registry.names())

    yield

    # ── Shutdown ────────────────────────────────────────────────────────────
    log.info("rigpa_stopping")
    await bus.publish(APP_STOPPING, {})
    await teardown_plugins(registry)
    graph_client = getattr(app.state, "graph_client", None)
    if graph_client is not None:
        graph_client.close()
    await close_redis()
    await close_neo4j_driver()
    await close_qdrant_client()
    await close_ollama_client()
    await close_engine()
    shutdown_observability()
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
    app.include_router(metrics_router)  # GET /metrics (Prometheus scrape)
    app.include_router(v1_router, prefix="/api/v1")

    return app


# Module-level app instance consumed by uvicorn
app: FastAPI = create_app()
