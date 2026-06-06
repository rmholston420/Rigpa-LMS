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
                "plugins": {
                    "neurolink": {
                        "status": "ok",
                        "hardware_connected": true,
                        "adapter": "MockAdapter"
                    }
                }
            }
        }
    """
    db_ok = await check_db_health()
    redis_ok = await check_redis_health()

    # Collect plugin health from the PluginRegistry stored on app.state.
    # plugin.health_check() returns a dict — store it verbatim so the
    # full plugin status is visible.  A plugin is considered healthy when
    # its dict contains {"status": "ok"} or when it returns True.
    from rigpa.plugins.registry import PluginRegistry  # avoid circular at module level

    registry: PluginRegistry = getattr(request.app.state, "plugin_registry", None)
    plugin_details: dict[str, object] = {}
    plugins_ok: bool = True

    if registry is not None:
        for plugin in registry.all():
            try:
                result = await plugin.health_check()
                plugin_details[plugin.name] = result
                # A plugin is healthy if its status field is "ok" (or result is True)
                if isinstance(result, dict):
                    if result.get("status") not in ("ok", "degraded"):
                        plugins_ok = False
                elif not result:
                    plugins_ok = False
            except Exception as exc:  # noqa: BLE001
                log.warning("plugin_health_check_failed", plugin=plugin.name, error=str(exc))
                plugin_details[plugin.name] = {"status": "error", "error": str(exc)}
                plugins_ok = False

    all_ok = db_ok and redis_ok and plugins_ok

    body = {
        "status": "ok" if all_ok else "degraded",
        "checks": {
            "database": db_ok,
            "redis": redis_ok,
            "plugins": plugin_details,
        },
    }

    status_code = 200 if all_ok else 503
    log.info("health_check", status=body["status"], checks=body["checks"])
    return JSONResponse(content=body, status_code=status_code)
