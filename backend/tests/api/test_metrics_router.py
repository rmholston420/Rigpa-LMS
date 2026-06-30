"""Tests for ``GET /metrics`` (Group J - Slice 1.J1)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from prometheus_client import Counter

from rigpa.core.observability import prometheus_registry

pytestmark = pytest.mark.phase1


@pytest.mark.asyncio
async def test_metrics_endpoint_returns_200(client: AsyncClient) -> None:
    r = await client.get("/metrics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")


@pytest.mark.asyncio
async def test_metrics_endpoint_exposes_registered_counters(
    client: AsyncClient,
) -> None:
    # Register a counter against the process-wide registry, then confirm it
    # shows up in the exposition output. ``try/finally`` is intentionally
    # avoided: Prometheus client does not support unregistering once a
    # collector is attached, so we use a deliberately unique name per run.
    name = "rigpa_test_metric_total"
    registry = prometheus_registry()
    # Re-registration with the same name raises; use a fresh suffix per call.
    import uuid

    metric_name = f"{name}_{uuid.uuid4().hex[:8]}"
    counter = Counter(
        metric_name,
        "Synthetic counter used by the /metrics endpoint test.",
        registry=registry,
    )
    counter.inc(3)

    r = await client.get("/metrics")
    assert r.status_code == 200
    assert metric_name in r.text
    # Prometheus suffixes the value series with ``_total`` already encoded in
    # the metric name; assert the value text is present.
    assert "3.0" in r.text
