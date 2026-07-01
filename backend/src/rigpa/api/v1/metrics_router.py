"""``GET /metrics`` - Prometheus scrape endpoint (ADR-044).

Mounted at the application root by :mod:`rigpa.main` (not under
``/api/v1`` so that Prometheus configurations match the
``hostname:port/metrics`` convention).
"""

from __future__ import annotations

from fastapi import APIRouter, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from rigpa.core.observability import prometheus_registry

router = APIRouter()


@router.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    """Expose the process-wide Prometheus :class:`CollectorRegistry`.

    Returns plain text in the standard Prometheus exposition format.
    """
    body = generate_latest(prometheus_registry())
    return Response(content=body, media_type=CONTENT_TYPE_LATEST)
