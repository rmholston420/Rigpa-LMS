"""Optional MCP server stub for the Magi plugin.

Real plugins expose a ``fastapi-mcp`` server here (ADR-011a: OAuth JWT +
server-side input-schema validation). Slice 5.1 leaves the module empty so
``HasMCPServer`` is opt-in — the council MCP surface lands in a later slice.
"""
