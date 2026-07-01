"""Knowsys MCP server — FastAPI application (Slice 2.11, ADR-011a / ADR-027).

Exposes the four Knowsys tools (:mod:`mcp_servers.knowsys.tools`) over HTTP
under ``/tools/{tool_name}``. Every route:

1. Requires a bearer JWT with ``iss='rigpa-lms'`` and ``aud='rigpa-knowsys-mcp'``
   (validated by :func:`rigpa.domains.governance.mcp_tokens.middleware.require_mcp_token`).
2. Enforces the scope declared in ADR-011a (``notes:read``, ``notes:write``,
   ``review:read``).
3. Validates the request body server-side via a Pydantic input model — FastAPI
   returns HTTP 422 for malformed input **before** the handler runs, so the
   "input schema validation" contract from ADR-011a is enforced by the type
   system rather than by hand-rolled checks inside each handler.

Port binding: the spec allocates port 8011 for stand-alone uvicorn
deployments (``uvicorn mcp_servers.knowsys.server:app --port 8011``). Nothing
in this module binds a port at import time — the aggregating proxy in
:mod:`rigpa.mcp_proxy` mounts this app as a sub-router at ``/mcp/knowsys``,
and the plugin's ``get_mcp_server()`` factory returns the same app instance
for direct in-process wiring. Tests use FastAPI ``TestClient`` and never
touch the network.

Optional ``fastapi-mcp`` integration: when the ``mcp`` extras group is
installed, :func:`_attach_fastapi_mcp` wraps the app so MCP-native clients
can discover the tools via the standard MCP handshake. When absent, the
plain HTTP surface above is still fully functional — this keeps the CI test
environment lean and satisfies the "acceptance = HTTP 200/401/422 responses"
spec verbatim.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Final

import structlog
from fastapi import Depends, FastAPI
from rigpa.core.database import get_session
from rigpa.domains.governance.mcp_tokens.middleware import require_mcp_token
from rigpa.domains.governance.mcp_tokens.service import MCPTokenClaims
from sqlalchemy.ext.asyncio import AsyncSession

from mcp_servers.knowsys.tools import (
    CreateNoteInput,
    CreateNoteOutput,
    GetReviewQueueInput,
    GetReviewQueueOutput,
    ListTagsInput,
    ListTagsOutput,
    SearchNotesInput,
    SearchNotesOutput,
)
from mcp_servers.knowsys.tools import (
    create_note as _tool_create_note,
)
from mcp_servers.knowsys.tools import (
    get_review_queue as _tool_get_review_queue,
)
from mcp_servers.knowsys.tools import (
    list_tags as _tool_list_tags,
)
from mcp_servers.knowsys.tools import (
    search_notes as _tool_search_notes,
)

log = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Audience + scope constants (ADR-011a token contract)
# ---------------------------------------------------------------------------

KNOWSYS_MCP_AUDIENCE: Final[str] = "rigpa-knowsys-mcp"
"""JWT ``aud`` claim required on every Knowsys MCP tool call."""

SCOPE_NOTES_READ: Final[str] = "notes:read"
"""Scope required by ``search_notes`` and ``list_tags`` (read-only note surface)."""

SCOPE_NOTES_WRITE: Final[str] = "notes:write"
"""Scope required by ``create_note`` (write surface — spec §2.11 line 519)."""

SCOPE_REVIEW_READ: Final[str] = "review:read"
"""Scope required by ``get_review_queue`` (FSRS card surface, ADR-018)."""


# ---------------------------------------------------------------------------
# Dependency callables
#
# Built once at module load time — :func:`require_mcp_token` returns a
# stateless async callable, and hoisting the three variants to module
# scope lets FastAPI's ``get_type_hints`` see them when it resolves the
# ``Annotated[..., Depends(...)]`` route parameters under
# ``from __future__ import annotations`` (route bodies otherwise fail
# to resolve function-local references and silently drop the dependency,
# causing FastAPI to treat ``claims`` as a query field).
# ---------------------------------------------------------------------------

require_notes_read: Callable[..., object] = require_mcp_token(  # type: ignore[assignment]
    expected_aud=KNOWSYS_MCP_AUDIENCE,
    required_scope=SCOPE_NOTES_READ,
)
require_notes_write: Callable[..., object] = require_mcp_token(  # type: ignore[assignment]
    expected_aud=KNOWSYS_MCP_AUDIENCE,
    required_scope=SCOPE_NOTES_WRITE,
)
require_review_read: Callable[..., object] = require_mcp_token(  # type: ignore[assignment]
    expected_aud=KNOWSYS_MCP_AUDIENCE,
    required_scope=SCOPE_REVIEW_READ,
)


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------


def build_knowsys_mcp_app() -> FastAPI:
    """Return the FastAPI application hosting the Knowsys MCP tool routes.

    Factory rather than a module-level singleton because tests need a
    fresh instance per test (dependency overrides mutate app state); the
    plugin's ``get_mcp_server()`` cache holds the production instance so
    runtime callers still get a single app.
    """
    app = FastAPI(
        title="Knowsys MCP Server",
        version="0.1.0",
        # Docs are noise for an MCP-only surface; disable so scanners
        # don't index the tool list on port 8011.
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    _register_routes(app)
    _attach_fastapi_mcp(app)
    return app


def _register_routes(app: FastAPI) -> None:
    """Wire the four tool routes with per-tool JWT gating.

    The three module-level dependency callables (``require_notes_read``,
    ``require_notes_write``, ``require_review_read``) are referenced by
    string annotation from the route signatures below. FastAPI resolves
    them at ``app.post`` registration time via ``get_type_hints`` — they
    MUST live at module scope for that lookup to succeed under
    ``from __future__ import annotations``.
    """

    @app.post(
        "/tools/search_notes",
        response_model=SearchNotesOutput,
        tags=["knowsys-mcp"],
        summary="Search notes by lexical query.",
    )
    async def _search_notes(
        payload: SearchNotesInput,
        session: Annotated[AsyncSession, Depends(get_session)],
        claims: Annotated[MCPTokenClaims, Depends(require_notes_read)],
    ) -> SearchNotesOutput:
        # ``claims`` is referenced so the dependency runs; the sub id is
        # logged for the observability trail (ADR-011a §Audit).
        log.info(
            "mcp_tool_call",
            tool="search_notes",
            sub=claims.sub,
            top_k=payload.top_k,
        )
        return await _tool_search_notes(session, payload)

    @app.post(
        "/tools/create_note",
        response_model=CreateNoteOutput,
        tags=["knowsys-mcp"],
        summary="Create a new note (defaults to 00-inbox).",
    )
    async def _create_note(
        payload: CreateNoteInput,
        session: Annotated[AsyncSession, Depends(get_session)],
        claims: Annotated[MCPTokenClaims, Depends(require_notes_write)],
    ) -> CreateNoteOutput:
        log.info(
            "mcp_tool_call",
            tool="create_note",
            sub=claims.sub,
            para_folder=payload.para_folder,
            tag_count=len(payload.tags),
        )
        return await _tool_create_note(session, payload)

    @app.post(
        "/tools/get_review_queue",
        response_model=GetReviewQueueOutput,
        tags=["knowsys-mcp"],
        summary="Return every FSRS card whose due_date <= today.",
    )
    async def _get_review_queue(
        payload: GetReviewQueueInput,
        session: Annotated[AsyncSession, Depends(get_session)],
        claims: Annotated[MCPTokenClaims, Depends(require_review_read)],
    ) -> GetReviewQueueOutput:
        log.info("mcp_tool_call", tool="get_review_queue", sub=claims.sub)
        return await _tool_get_review_queue(session, payload)

    @app.post(
        "/tools/list_tags",
        response_model=ListTagsOutput,
        tags=["knowsys-mcp"],
        summary="Return distinct tag names starting with prefix.",
    )
    async def _list_tags(
        payload: ListTagsInput,
        session: Annotated[AsyncSession, Depends(get_session)],
        claims: Annotated[MCPTokenClaims, Depends(require_notes_read)],
    ) -> ListTagsOutput:
        log.info(
            "mcp_tool_call",
            tool="list_tags",
            sub=claims.sub,
            prefix_len=len(payload.prefix),
        )
        return await _tool_list_tags(session, payload)


def _attach_fastapi_mcp(app: FastAPI) -> None:
    """Best-effort ``fastapi-mcp`` mount.

    The ``mcp`` extras group is optional (see ``pyproject.toml``); when
    ``fastapi-mcp`` is not installed we log and no-op so the plain HTTP
    surface remains fully functional. This keeps the required-python
    matrix minimal and lets acceptance tests run without adding a heavy
    optional dep to the CI environment.
    """
    try:
        from fastapi_mcp import FastApiMCP  # type: ignore[import-not-found]
    except ImportError:
        log.debug(
            "fastapi_mcp_not_installed",
            reason="optional extras group 'mcp' absent; HTTP surface remains active",
        )
        return

    mcp = FastApiMCP(  # pragma: no cover — exercised only with the optional dep.
        app,
        name="knowsys",
        description="Knowsys MCP server (notes / tags / review queue).",
    )
    mcp.mount()


# ---------------------------------------------------------------------------
# Module-level app for `uvicorn mcp_servers.knowsys.server:app`.
# ---------------------------------------------------------------------------
#
# Constructed at import time so the stand-alone process on port 8011 has
# a stable ASGI callable. Tests never import this instance — they call
# :func:`build_knowsys_mcp_app` to get a fresh app that owns its own
# dependency-override dict.
app: Final[FastAPI] = build_knowsys_mcp_app()


__all__ = [
    "KNOWSYS_MCP_AUDIENCE",
    "SCOPE_NOTES_READ",
    "SCOPE_NOTES_WRITE",
    "SCOPE_REVIEW_READ",
    "app",
    "build_knowsys_mcp_app",
]
