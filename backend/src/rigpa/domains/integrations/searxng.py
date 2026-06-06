"""domains/integrations/searxng.py — SearXNG search integration."""
from __future__ import annotations

import logging
from typing import Any

import httpx

from rigpa.core.config import settings
from rigpa.domains.integrations.schemas import SearchRequest, SearchResponse, SearchResult

logger = logging.getLogger(__name__)


def _base_url() -> str:
    return str(settings.searxng_base_url).rstrip("/")


class SearXNGClient:
    """Class interface for SearXNG search."""

    async def search(
        self,
        query: str,
        engines: list[str] | None = None,
        num_results: int = 10,
        language: str = "en",
    ) -> SearchResponse:
        return await search(query, engines=engines, num_results=num_results, language=language)


# ---------------------------------------------------------------------------
# Module-level implementation
# ---------------------------------------------------------------------------

async def search(
    query: str,
    engines: list[str] | None = None,
    num_results: int = 10,
    language: str = "en",
) -> SearchResponse:
    params: dict[str, Any] = {
        "q": query,
        "format": "json",
        "language": language,
        "pageno": 1,
    }
    if engines:
        params["engines"] = ",".join(engines)

    async with httpx.AsyncClient(timeout=30) as client:
        try:
            resp = await client.get(f"{_base_url()}/search", params=params)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            logger.warning("SearXNG search failed: %s", exc)
            return SearchResponse(query=query, results=[], total=0)

    results = [
        SearchResult(
            title=r.get("title", ""),
            url=r.get("url", ""),
            snippet=r.get("content"),
            engine=r.get("engine"),
        )
        for r in data.get("results", [])[:num_results]
    ]
    return SearchResponse(query=query, results=results, total=len(results))
