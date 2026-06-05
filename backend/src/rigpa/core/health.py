"""
rigpa.core.health — /health and /healthz endpoints.

The /health endpoint performs live dependency checks (DB, Redis, plugins).
The /healthz endpoint is a lightweight Kubernetes-style liveness probe that
returns immediately without touching any dependency.
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from rigpa.core.database import check_db_health
from rigpa.core.redis import check_redis_health

log = structlog.get_logger(__name__)

router = APIRouter(tags=["health"])


@router.get("/healthz", response_class=PlainTextResponse)
async def liveness() -> str:
    """
    Lightweight liveness probe — no dependency checks.
    Returns HTTP 200 with body ``ok`` when the process is alive.
    """
    return "ok"


@router.get("/health")
async def readiness(request: Request) -> JSONResponse:
    """
    Readiness probe — checks all critical dependencies.

    Returns 200 if all checks pass, 503 if any check fails.
    Body example::

        {
            "status": "ok",
            "checks": {
                "database": true,
                "redis": true,
                "plugins": {"neurolink": true}
            }
        }
    """
    db_ok = await check_db_health()
    redis_ok = await check_redis_health()

    # Collect plugin health from the registry (set during lifespan startup)
    plugin_registry: dict = getattr(request.app.state, "plugin_registry", {})
    plugin_checks: dict[str, bool] = {}
    for name, plugin in plugin_registry.items():
        try:
            checker = getattr(plugin, "health_check", None)
            plugin_checks[name] = await checker() if callable(checker) else True
        except Exception as exc:
            log.warning("plugin_health_check_failed", plugin=name, error=str(exc))
            plugin_checks[name] = False

    all_ok = db_ok and redis_ok and all(plugin_checks.values())

    body = {
        "status": "ok" if all_ok else "degraded",
        "checks": {
            "database": db_ok,
            "redis": redis_ok,
            "plugins": plugin_checks,
        },
    }

    status_code = 200 if all_ok else 503
    log.info("health_check", status=body["status"], checks=body["checks"])
    return JSONResponse(content=body, status_code=status_code)
