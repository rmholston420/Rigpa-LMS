"""tests/test_integrations.py — Integration domain unit tests (no real hardware)."""
from __future__ import annotations

import pytest

from rigpa_lms.domains.integrations.schemas import (
    BrowseRequest,
    SearchRequest,
    SearchResponse,
    SearchResult,
)
from rigpa_lms.domains.integrations import searxng, browser_agent


# ── SearXNG ───────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_searxng_returns_empty_on_connection_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """When SearXNG is unreachable, return empty SearchResponse without raising."""
    import httpx

    async def mock_get(*args, **kwargs):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)
    result = await searxng.search("test query")
    assert isinstance(result, SearchResponse)
    assert result.results == []
    assert result.total == 0


# ── Browser Agent ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_browse_returns_empty_on_connection_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """When HTTP request fails, return BrowseResponse with status_code=0."""
    import httpx

    async def mock_get(*args, **kwargs):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)
    req = BrowseRequest(url="http://example.com")
    result = await browser_agent.browse(req)
    assert result.status_code == 0
    assert result.text is None
