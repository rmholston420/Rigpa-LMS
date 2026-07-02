"""Backlinks HTTP surface (Slice 2.6 spec line 372).

Exposes ``GET /api/v1/knowsys/graph/{note_id}/backlinks`` \u2014 returns every
resolved incoming link (``notes_links`` row whose ``target_note_id ==
note_id``). Broken links (``target_note_id IS NULL``) are, by definition,
not backlinks of any specific target and therefore never appear here.

Response shape mirrors the retrieval-search envelope for consumer
convenience:

    {
      "note_id": "...",
      "backlinks": [
        {"source_note_id": "...", "anchor_text": "...",
         "raw_target": "...", "is_broken": false},
        ...
      ],
      "count": <int>
    }
"""

from __future__ import annotations

import uuid
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from rigpa.core.database import get_session
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_knowsys.services.graph_service import get_backlinks

log = structlog.get_logger(__name__)

router = APIRouter(tags=["knowsys-graph"])


class BacklinkHit(BaseModel):
    """One incoming wikilink row."""

    source_note_id: uuid.UUID
    anchor_text: str
    raw_target: str
    is_broken: bool = Field(
        default=False,
        description=(
            "Always False in this response: broken links have no resolved "
            "target and therefore are not backlinks of any note."
        ),
    )


class BacklinksResponse(BaseModel):
    """Envelope for the backlinks endpoint."""

    note_id: uuid.UUID
    backlinks: list[BacklinkHit]
    count: int


@router.get(
    "/graph/{note_id}/backlinks",
    response_model=BacklinksResponse,
    summary="Return every note that links to ``note_id`` via ``[[wikilink]]``.",
    responses={
        200: {"description": "Backlinks retrieved (possibly empty list)."},
    },
)
async def get_note_backlinks(
    note_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> BacklinksResponse:
    """Return the ``notes_links`` rows whose ``target_note_id`` matches ``note_id``.

    Empty response (``count == 0``) is legitimate for standalone notes and
    is not an error \u2014 the endpoint never returns 404 on unknown note ids
    because "no backlinks" and "unknown note" are indistinguishable in the
    single-plugin, no-cross-FK data model (ADR-007).
    """
    results = await get_backlinks(session, note_id=note_id)
    hits = [
        BacklinkHit(
            source_note_id=r.source_note_id,
            anchor_text=r.anchor_text,
            raw_target=r.raw_target,
            is_broken=r.is_broken,
        )
        for r in results
    ]
    return BacklinksResponse(note_id=note_id, backlinks=hits, count=len(hits))


# =========================================================================
# Slice C.2 — Layer 2 (embedded Kuzu property graph) read surface.
# =========================================================================


class PropertyGraphNode(BaseModel):
    """One node in the embedded property graph (a ``Note`` vertex)."""

    id: str


class PropertyGraphEdge(BaseModel):
    """One ``LINKS_TO`` edge between two ``Note`` vertices."""

    src: str
    dst: str
    anchor_text: str | None = None


class PropertyGraphOut(BaseModel):
    """The whole property graph: every ``Note`` node and ``LINKS_TO`` edge."""

    nodes: list[PropertyGraphNode]
    edges: list[PropertyGraphEdge]


@router.get(
    "/graph/property",
    response_model=PropertyGraphOut,
    summary="Return the whole embedded Kuzu property graph (Layer 2).",
    responses={
        200: {
            "description": (
                "Property graph retrieved. Returns an empty graph "
                "(``{nodes: [], edges: []}``) when no healthy Kuzu client is "
                "bound — graceful degradation, never a 5xx."
            )
        },
    },
)
async def get_property_graph(request: Request) -> PropertyGraphOut:
    """Read the embedded Kuzu property graph (``Note`` nodes, ``LINKS_TO`` edges).

    Resolves the graph client defensively from ``app.state``. When it is
    absent, unhealthy, or does not implement ``query_cypher`` (e.g. the
    NoopGraphClient fallback), an EMPTY graph is returned with HTTP 200 so
    the caller degrades gracefully rather than erroring when Kuzu is not
    installed/bound.
    """
    empty = PropertyGraphOut(nodes=[], edges=[])

    graph_client = getattr(request.app.state, "graph_client", None)
    if graph_client is None:
        return empty
    if not hasattr(graph_client, "query_cypher"):
        return empty
    try:
        if not graph_client.is_healthy():
            return empty
    except Exception:  # pragma: no cover — health probe must never raise
        return empty

    node_rows = graph_client.query_cypher("MATCH (n:Note) RETURN n.id AS id")
    edge_rows = graph_client.query_cypher(
        "MATCH (a:Note)-[r:LINKS_TO]->(b:Note) "
        "RETURN a.id AS src, b.id AS dst, r.anchor_text AS anchor_text"
    )
    nodes = [PropertyGraphNode(id=row["id"]) for row in node_rows]
    edges = [
        PropertyGraphEdge(
            src=row["src"],
            dst=row["dst"],
            anchor_text=row.get("anchor_text"),
        )
        for row in edge_rows
    ]
    return PropertyGraphOut(nodes=nodes, edges=edges)


__all__ = [
    "BacklinkHit",
    "BacklinksResponse",
    "PropertyGraphEdge",
    "PropertyGraphNode",
    "PropertyGraphOut",
    "router",
]
