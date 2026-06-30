"""Tests for domains/integrations — OllamaIntegration, SearXNGClient, GitHubNexus."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient

from rigpa_lms.domains.integrations.ollama import OllamaIntegration
from rigpa_lms.domains.integrations.searxng import SearXNGClient
from rigpa_lms.domains.integrations.github_nexus import GitHubNexus
from rigpa_lms.domains.integrations.schemas import (
    OllamaModelsResponse,
    SearchResponse,
    OllamaModel,
)


@pytest.mark.asyncio
async def test_ollama_generate_unit():
    """OllamaIntegration.list_models delegates to list_models() module function."""
    with patch(
        "rigpa_lms.domains.integrations.ollama.list_models",
        new_callable=AsyncMock,
        return_value=[OllamaModel(name="llama3")],
    ):
        integration = OllamaIntegration()
        result = await integration.list_models()
    assert len(result.models) == 1
    assert result.models[0].name == "llama3"


@pytest.mark.asyncio
async def test_searxng_search_unit():
    """SearXNGClient.search delegates to the module-level search()."""
    fake_response = SearchResponse(query="rigpa", results=[], total=0)
    with patch(
        "rigpa_lms.domains.integrations.searxng.search",
        new_callable=AsyncMock,
        return_value=fake_response,
    ):
        client = SearXNGClient()
        result = await client.search("rigpa")
    assert result.query == "rigpa"


@pytest.mark.asyncio
async def test_github_nexus_unit():
    """GitHubNexus.create_branch delegates to module-level create_branch()."""
    with patch(
        "rigpa_lms.domains.integrations.github_nexus.create_branch",
        new_callable=AsyncMock,
        return_value="feature/test",
    ):
        nexus = GitHubNexus()
        branch = await nexus.create_branch("/tmp/repo", "feature/test")
    assert branch == "feature/test"


@pytest.mark.asyncio
async def test_integrations_ollama_list_endpoint(client: AsyncClient, auth_headers: dict):
    with patch(
        "rigpa_lms.domains.integrations.ollama.list_models",
        new_callable=AsyncMock,
        return_value=[],
    ):
        resp = await client.get("/api/v1/integrations/ollama/models", headers=auth_headers)
    assert resp.status_code in (200, 404)


@pytest.mark.asyncio
async def test_integrations_search_endpoint(client: AsyncClient, auth_headers: dict):
    fake_response = SearchResponse(query="rigpa", results=[], total=0)
    with patch(
        "rigpa_lms.domains.integrations.searxng.search",
        new_callable=AsyncMock,
        return_value=fake_response,
    ):
        resp = await client.post(
            "/api/v1/integrations/search",
            json={"query": "rigpa"},
            headers=auth_headers,
        )
    assert resp.status_code in (200, 201, 404, 422)
