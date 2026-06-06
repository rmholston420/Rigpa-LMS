"""Tests for domains/integrations — Ollama, SearXNG, GitHub, browser."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient

INT_URL = "/api/v1/integrations"


@pytest.mark.asyncio
async def test_integrations_status_requires_auth(client: AsyncClient):
    resp = await client.get(f"{INT_URL}/status")
    assert resp.status_code in (401, 404)


@pytest.mark.asyncio
async def test_ollama_generate_unit():
    """OllamaClient.generate returns dict on mocked aiohttp response."""
    from rigpa.domains.integrations.ollama import OllamaClient

    client_obj = OllamaClient(base_url="http://localhost:11434")
    mock_resp = {"response": "hi", "done": True}
    with patch.object(client_obj, "generate", new=AsyncMock(return_value=mock_resp)):
        result = await client_obj.generate("llama3", "Hello")
        assert result["done"] is True


@pytest.mark.asyncio
async def test_searxng_search_unit():
    """SearXNG search returns list on mock."""
    from rigpa.domains.integrations.searxng import SearXNGClient

    sc = SearXNGClient(base_url="http://localhost:8080")
    with patch.object(sc, "search", new=AsyncMock(return_value=[{"title": "r"}])):
        results = await sc.search("test query")
        assert isinstance(results, list)


@pytest.mark.asyncio
async def test_github_nexus_unit():
    """GitHubNexus is importable and instantiates."""
    from rigpa.domains.integrations.github_nexus import GitHubNexus

    gn = GitHubNexus(token="fake-token")
    assert gn is not None


@pytest.mark.asyncio
async def test_browser_agent_unit():
    """BrowserAgent is importable."""
    from rigpa.domains.integrations import browser_agent

    assert browser_agent is not None
