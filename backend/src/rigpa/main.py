"""
rigpa.main
───────────
FastAPI application factory and lifespan.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from rigpa.core.config import settings
from rigpa.core.logging import configure_logging, get_logger
from rigpa.core.plugins import PluginRegistry, load_plugins
from rigpa.core.redis import close_redis
from rigpa.core.events.bus import get_event_bus
from rigpa.core.events import types as EventTypes

configure_logging()
log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan: startup → yield → shutdown."""
    log.info("rigpa_startup", env=settings.rigpa_env)

    registry = PluginRegistry()
    app.state.plugin_registry = registry
    app.state.event_bus = get_event_bus()

    load_plugins(registry)
    for plugin in registry:
        await plugin.startup(app)
        log.info("plugin_started", name=plugin.name)

    await app.state.event_bus.publish(EventTypes.SYSTEM_STARTUP, {"env": settings.rigpa_env})

    yield

    await app.state.event_bus.publish(EventTypes.SYSTEM_SHUTDOWN, {})

    for plugin in registry:
        try:
            await plugin.shutdown()
            log.info("plugin_stopped", name=plugin.name)
        except Exception as exc:
            log.error("plugin_shutdown_error", name=plugin.name, error=str(exc))

    await close_redis()
    log.info("rigpa_shutdown")


def create_app() -> FastAPI:
    """Application factory."""
    app = FastAPI(
        title="Rigpa v3",
        version="3.0.0",
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        openapi_url="/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from rigpa.core.health import router as health_router  # noqa: PLC0415
    app.include_router(health_router)

    from rigpa.api.v1.router import router as v1_router  # noqa: PLC0415
    app.include_router(v1_router, prefix="/api/v1")

    return app


app = create_app()
