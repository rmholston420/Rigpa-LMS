"""domains/integrations/browser_agent.py — Web scraping via httpx + BeautifulSoup4."""
from __future__ import annotations

import logging

import httpx
from bs4 import BeautifulSoup, Tag

from rigpa_lms.domains.integrations.schemas import BrowseRequest, BrowseResponse

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


class BrowserAgent:
    """Async web scraping agent using httpx + BeautifulSoup4."""

    async def browse(
        self,
        url: str,
        extract_text: bool = True,
        extract_links: bool = False,
        # Accept float at the method boundary; coerce to int for BrowseRequest
        timeout_seconds: float = 15.0,
    ) -> BrowseResponse:
        req = BrowseRequest(
            url=url,
            extract_text=extract_text,
            extract_links=extract_links,
            timeout_seconds=int(timeout_seconds),
        )
        return await _browse(req)


async def _browse(req: BrowseRequest) -> BrowseResponse:
    async with httpx.AsyncClient(
        headers=_HEADERS,
        follow_redirects=True,
        timeout=float(req.timeout_seconds),
    ) as client:
        try:
            resp = await client.get(req.url)
            status_code = resp.status_code
            html = resp.text
        except Exception as exc:  # noqa: BLE001
            logger.warning("Browse failed for %s: %s", req.url, exc)
            return BrowseResponse(
                url=req.url, title=None, text=None, links=[], status_code=0
            )

    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.string.strip() if soup.title and soup.title.string else None
    text: str | None = None
    links: list[str] = []

    if req.extract_text:
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = " ".join(soup.get_text(separator=" ").split())

    if req.extract_links:
        links = [
            str(a["href"])
            for a in soup.find_all("a", href=True)
            if isinstance(a, Tag) and str(a["href"]).startswith("http")
        ]

    return BrowseResponse(
        url=req.url,
        title=title,
        text=text,
        links=links,
        status_code=status_code,
    )


# Module-level convenience wrapper (backward compat)
async def browse(req: BrowseRequest) -> BrowseResponse:
    return await _browse(req)
