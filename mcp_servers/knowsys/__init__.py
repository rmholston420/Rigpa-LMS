"""Knowsys MCP server package (Slice 2.11, ADR-011a / ADR-027).

Hosts the ``fastapi-mcp`` server (port 8011) that exposes the four
Knowsys tools — ``search_notes``, ``create_note``, ``get_review_queue``,
``list_tags`` — to MCP-speaking clients (Magi, the aggregating proxy in
:mod:`rigpa.mcp_proxy`, and interactive callers).

Public surface:

* :func:`build_knowsys_mcp_app` — construct the FastAPI application that
  hosts the tool routes. Every route is gated by
  :func:`rigpa.domains.governance.mcp_tokens.middleware.require_mcp_token`
  against ``aud="rigpa-knowsys-mcp"`` and the appropriate ``notes:read``,
  ``notes:write``, or ``review:read`` scope.

The module intentionally exposes a *FastAPI application* (not a subprocess
manager) so the plugin can:

1. Satisfy the ``HasMCPServer`` Protocol (``get_mcp_server() -> object``)
   returned as this app.
2. Run either as a mounted sub-app under the kernel's aggregating proxy
   (Group K work) or as a stand-alone uvicorn process on port 8011 for
   local development. The subprocess-lifecycle wiring in
   :meth:`KnowsysPlugin.startup` is opt-in and defaults to a no-op so
   tests never bind a real port.

Optional dep: ``fastapi-mcp`` (extras group ``mcp``). Absent the extra,
the tools remain callable via plain HTTP JSON routes so acceptance tests
and CI stay green without installing the optional package.
"""

from __future__ import annotations

from mcp_servers.knowsys.server import (
    KNOWSYS_MCP_AUDIENCE,
    SCOPE_NOTES_READ,
    SCOPE_NOTES_WRITE,
    SCOPE_REVIEW_READ,
    build_knowsys_mcp_app,
)

__all__ = [
    "KNOWSYS_MCP_AUDIENCE",
    "SCOPE_NOTES_READ",
    "SCOPE_NOTES_WRITE",
    "SCOPE_REVIEW_READ",
    "build_knowsys_mcp_app",
]
