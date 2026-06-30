"""Integration tests for rigpa_lms.core.health — /healthz and /health endpoints."""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, patch, MagicMock

from rigpa_lms.main import create_app


@pytest_asyncio.fixture
async def health_client():
    """Minimal ASGI client with a fresh app per test."""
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
        assert resp.status_code in (200, 503)
        body = resp.json()
        assert "status" in body
        assert "checks" in body
        assert "database" in body["checks"]
        assert "redis" in body["checks"]

    @pytest.mark.asyncio
    async def test_health_returns_200_when_all_ok(self, health_client: AsyncClient):
        with (
            patch("rigpa_lms.core.health.check_db_health", new_callable=AsyncMock, return_value=True),
            patch("rigpa_lms.core.health.check_redis_health", new_callable=AsyncMock, return_value=True),
        ):
            resp = await health_client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    @pytest.mark.asyncio
    async def test_health_returns_503_when_db_down(self, health_client: AsyncClient):
        with (
            patch("rigpa_lms.core.health.check_db_health", new_callable=AsyncMock, return_value=False),
            patch("rigpa_lms.core.health.check_redis_health", new_callable=AsyncMock, return_value=True),
        ):
            resp = await health_client.get("/health")
        assert resp.status_code == 503
        assert resp.json()["status"] == "degraded"

    @pytest.mark.asyncio
    async def test_health_returns_503_when_redis_down(self, health_client: AsyncClient):
        with (
            patch("rigpa_lms.core.health.check_db_health", new_callable=AsyncMock, return_value=True),
            patch("rigpa_lms.core.health.check_redis_health", new_callable=AsyncMock, return_value=False),
        ):
            resp = await health_client.get("/health")
        assert resp.status_code == 503

    @pytest.mark.asyncio
    async def test_health_with_plugin_registry(self, health_client: AsyncClient):
        """When app.state.plugin_registry is set, /health includes plugin checks.

        The health handler reads registry from request.app.state directly —
        so we set it on the ASGI app's state object before the request,
        no patching of PluginRegistry class needed.
        """
        mock_plugin = MagicMock()
        mock_plugin.name = "test_plugin"
        mock_plugin.health_check = AsyncMock(return_value={"status": "ok"})

        mock_registry = MagicMock()
        mock_registry.all.return_value = [mock_plugin]

        # Retrieve the underlying ASGI app from the transport and inject state
        asgi_app = health_client._transport.app  # type: ignore[attr-defined]
        asgi_app.state.plugin_registry = mock_registry

        with (
            patch("rigpa_lms.core.health.check_db_health", new_callable=AsyncMock, return_value=True),
            patch("rigpa_lms.core.health.check_redis_health", new_callable=AsyncMock, return_value=True),
        ):
            resp = await health_client.get("/health")

        # Clean up injected state
        del asgi_app.state.plugin_registry

        assert resp.status_code == 200
        body = resp.json()
        assert "plugins" in body["checks"]
        assert body["checks"]["plugins"]["test_plugin"] == {"status": "ok"}

    @pytest.mark.asyncio
    async def test_health_reports_qdrant(self, health_client: AsyncClient):
        """Qdrant connectivity is reported under checks.qdrant."""
        with (
            patch("rigpa_lms.core.health.check_db_health", new_callable=AsyncMock, return_value=True),
            patch("rigpa_lms.core.health.check_redis_health", new_callable=AsyncMock, return_value=True),
            patch("rigpa_lms.core.health.check_qdrant_health", new_callable=AsyncMock, return_value=True),
        ):
            resp = await health_client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["checks"]["qdrant"] is True

    @pytest.mark.asyncio
    async def test_health_qdrant_down_is_non_fatal(self, health_client: AsyncClient):
        """An unreachable Qdrant must NOT degrade the endpoint to 503."""
        with (
            patch("rigpa_lms.core.health.check_db_health", new_callable=AsyncMock, return_value=True),
            patch("rigpa_lms.core.health.check_redis_health", new_callable=AsyncMock, return_value=True),
            patch("rigpa_lms.core.health.check_qdrant_health", new_callable=AsyncMock, return_value=False),
        ):
            resp = await health_client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["checks"]["qdrant"] is False
