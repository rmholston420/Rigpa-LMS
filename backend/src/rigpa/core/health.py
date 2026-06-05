"""
rigpa.core.health
──────────────────
Health check router: /health (detailed) and /healthz (liveness probe).
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from rigpa.core.database import check_db_health
from rigpa.core.redis import check_redis_health

router = APIRouter(tags=["health"])


@router.get("/health", include_in_schema=False)
async def health(request: Request) -> JSONResponse:
    """Detailed health check. Returns 200 if all critical services are up."""
    db_ok = await check_db_health()
    redis_ok = await check_redis_health()

    plugin_checks: dict[str, bool] = {}
    state = getattr(getattr(request, "app", None), "state", None)
    registry = getattr(state, "plugin_registry", None)
    if registry is not None:
        for name, plugin in registry.items():
            if hasattr(plugin, "health_check"):
                try:
                    plugin_checks[name] = await plugin.health_check()
                except Exception:
                    plugin_checks[name] = False

    all_ok = db_ok and redis_ok and all(plugin_checks.values())

    return JSONResponse(
        status_code=200 if all_ok else 503,
        content={
            "status": "ok" if all_ok else "degraded",
            "services": {
                "database": "ok" if db_ok else "error",
                "redis": "ok" if redis_ok else "error",
                **{k: ("ok" if v else "error") for k, v in plugin_checks.items()},
            },
        },
    )


@router.get("/healthz", include_in_schema=False)
async def healthz() -> JSONResponse:
    """Kubernetes liveness probe — always 200 if process is alive."""
    return JSONResponse(status_code=200, content={"status": "ok"})
