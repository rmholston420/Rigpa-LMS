"""Slice C.2 — property-graph read endpoint acceptance tests.

``GET /api/v1/knowsys/graph/property`` exposes Layer 2 (the embedded Kuzu
property graph) as ``{nodes, edges}``. These tests pin the two contracts:

* Graceful degradation: when no graph client is bound, or the bound client
  is unhealthy / lacks ``query_cypher`` (the NoopGraphClient fallback), the
  endpoint returns HTTP 200 with an EMPTY graph — never a 5xx.
* Happy path: a healthy client's ``query_cypher`` rows are mapped into the
  ``nodes``/``edges`` response shape.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from rigpa_knowsys.routers.graph import router as graph_router

PROPERTY_URL = "/api/v1/knowsys/graph/property"


class _FakeGraphClient:
    """Canned ``query_cypher`` results keyed by a marker in the query text."""

    def __init__(
        self,
        *,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        healthy: bool = True,
    ) -> None:
        self._nodes = nodes
        self._edges = edges
        self._healthy = healthy

    def is_healthy(self) -> bool:
        return self._healthy

    def query_cypher(
        self, cypher: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        if "LINKS_TO" in cypher:
            return self._edges
        return self._nodes


class _NoopLike:
    """Fallback that is healthy but does NOT implement ``query_cypher``."""

    def is_healthy(self) -> bool:
        return True


def _make_client(graph_client: object | None) -> AsyncClient:
    app = FastAPI()
    app.include_router(graph_router, prefix="/api/v1/knowsys")
    if graph_client is not None:
        app.state.graph_client = graph_client
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


class TestPropertyGraphDegradation:
    @pytest.mark.asyncio
    async def test_no_graph_client_returns_empty_graph(self) -> None:
        async with _make_client(None) as c:
            resp = await c.get(PROPERTY_URL)
        assert resp.status_code == 200, resp.text
        assert resp.json() == {"nodes": [], "edges": []}

    @pytest.mark.asyncio
    async def test_unhealthy_client_returns_empty_graph(self) -> None:
        client = _FakeGraphClient(nodes=[{"id": "n1"}], edges=[], healthy=False)
        async with _make_client(client) as c:
            resp = await c.get(PROPERTY_URL)
        assert resp.status_code == 200, resp.text
        assert resp.json() == {"nodes": [], "edges": []}

    @pytest.mark.asyncio
    async def test_noop_like_without_query_cypher_returns_empty_graph(self) -> None:
        async with _make_client(_NoopLike()) as c:
            resp = await c.get(PROPERTY_URL)
        assert resp.status_code == 200, resp.text
        assert resp.json() == {"nodes": [], "edges": []}


class TestPropertyGraphHappyPath:
    @pytest.mark.asyncio
    async def test_maps_nodes_and_edges(self) -> None:
        client = _FakeGraphClient(
            nodes=[{"id": "a"}, {"id": "b"}],
            edges=[{"src": "a", "dst": "b", "anchor_text": "see also"}],
        )
        async with _make_client(client) as c:
            resp = await c.get(PROPERTY_URL)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["nodes"] == [{"id": "a"}, {"id": "b"}]
        assert body["edges"] == [{"src": "a", "dst": "b", "anchor_text": "see also"}]

    @pytest.mark.asyncio
    async def test_null_anchor_text_preserved(self) -> None:
        client = _FakeGraphClient(
            nodes=[{"id": "a"}, {"id": "b"}],
            edges=[{"src": "a", "dst": "b", "anchor_text": None}],
        )
        async with _make_client(client) as c:
            resp = await c.get(PROPERTY_URL)
        assert resp.status_code == 200, resp.text
        assert resp.json()["edges"][0]["anchor_text"] is None
