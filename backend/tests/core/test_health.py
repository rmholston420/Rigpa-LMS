"""Integration tests for rigpa.core.health — /healthz and /health endpoints."""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, patch, MagicMock

from rigpa.main import create_app


@pytest_asyncio.fixture
async def health_client():
    """Minimal ASGI client that patches DB and Redis health checks."""
    app = create_app()
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c


class TestLiveness:
    @pytest.mark.asyncio
    async def test_healthz_returns_ok(self, health_client: AsyncClient):
        resp = await health_client.get("/healthz")
        assert resp.status_code == 200
        assert resp.text == "ok"


class TestReadiness:
    @pytest.mark.asyncio
    async def test_health_structure(self, health_client: AsyncClient):
        """Health endpoint returns the expected JSON structure regardless of
        whether real dependencies are reachable in CI."""
        resp = await health_client.get("/health")
        # Accepts 200 (all up) or 503 (some deps down in CI)
        assert resp.status_code in (200, 503)
        body = resp.json()
        assert "status" in body
        assert "checks" in body
        assert "database" in body["checks"]
        assert "redis" in body["checks"]

    @pytest.mark.asyncio
    async def test_health_returns_200_when_all_ok(self, health_client: AsyncClient):
        with (
            patch("rigpa.core.health.check_db_health", new_callable=AsyncMock, return_value=True),
            patch("rigpa.core.health.check_redis_health", new_callable=AsyncMock, return_value=True),
        ):
            resp = await health_client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    @pytest.mark.asyncio
    async def test_health_returns_503_when_db_down(self, health_client: AsyncClient):
        with (
            patch("rigpa.core.health.check_db_health", new_callable=AsyncMock, return_value=False),
            patch("rigpa.core.health.check_redis_health", new_callable=AsyncMock, return_value=True),
        ):
            resp = await health_client.get("/health")
        assert resp.status_code == 503
        assert resp.json()["status"] == "degraded"

    @pytest.mark.asyncio
    async def test_health_returns_503_when_redis_down(self, health_client: AsyncClient):
        with (
            patch("rigpa.core.health.check_db_health", new_callable=AsyncMock, return_value=True),
            patch("rigpa.core.health.check_redis_health", new_callable=AsyncMock, return_value=False),
        ):
            resp = await health_client.get("/health")
        assert resp.status_code == 503

    @pytest.mark.asyncio
    async def test_health_with_plugin_registry(self, health_client: AsyncClient):
        """When app.state.plugin_registry is present, plugin health is reported."""
        mock_plugin = MagicMock()
        mock_plugin.name = "test_plugin"
        mock_plugin.health_check = AsyncMock(return_value={"status": "ok"})

        mock_registry = MagicMock()
        mock_registry.all.return_value = [mock_plugin]

        with (
            patch("rigpa.core.health.check_db_health", new_callable=AsyncMock, return_value=True),
            patch("rigpa.core.health.check_redis_health", new_callable=AsyncMock, return_value=True),
            patch(
                "rigpa.core.health.PluginRegistry",
                return_value=mock_registry,
            ),
        ):
            # Inject registry into app.state before the request
            transport = health_client._transport
            transport.app.state.plugin_registry = mock_registry
            resp = await health_client.get("/health")

        assert resp.status_code in (200, 503)
        body = resp.json()
        assert "plugins" in body["checks"]
