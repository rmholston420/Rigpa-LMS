"""domains/integrations/browser_agent.py — Web scraping via httpx + BeautifulSoup4."""
from __future__ import annotations

import logging

import httpx
from bs4 import BeautifulSoup

from rigpa.domains.integrations.schemas import BrowseRequest, BrowseResponse

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


async def browse(req: BrowseRequest) -> BrowseResponse:
    async with httpx.AsyncClient(
        headers=_HEADERS,
        follow_redirects=True,
        timeout=req.timeout_seconds,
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
            a["href"]
            for a in soup.find_all("a", href=True)
            if str(a["href"]).startswith("http")
        ]

    return BrowseResponse(
        url=req.url,
        title=title,
        text=text,
        links=links,
        status_code=status_code,
    )
