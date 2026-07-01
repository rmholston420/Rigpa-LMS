"""Optional MCP server stub for the plugin scaffold.

Real plugins expose a ``fastapi-mcp`` server here (ADR-011a: OAuth JWT +
server-side input-schema validation). The scaffold leaves the module empty
so ``HasMCPServer`` is opt-in — remove this file if the plugin does not
expose MCP tools.
"""
