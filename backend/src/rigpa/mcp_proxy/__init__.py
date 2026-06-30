"""rigpa.mcp_proxy - reverse-proxy front-end for plugin MCP servers.

Stub package introduced in Phase 1 / Group I / Slice 1.I2. No plugin MCP
servers exist yet; this package reserves the import path and documents the
intended seam:

* Future routes here will accept inbound requests bearing an MCP token
  minted by :mod:`rigpa.domains.governance.mcp_tokens`,
* validate the JWT against the requested audience via
  :func:`rigpa.domains.governance.mcp_tokens.middleware.require_mcp_token`,
* and forward the request body to the matching plugin's MCP transport.

Wiring of upstream transports is deferred to a later phase once the plugin
runtime contract (Group K) is finalized.
"""

from __future__ import annotations

__all__: list[str] = []
