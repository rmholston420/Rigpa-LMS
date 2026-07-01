"""Knowsys MCP server stub.

Slice 2.11 wires the real ``fastapi-mcp`` server here (ADR-011a: OAuth JWT
+ server-side input-schema validation). Slice 2.1 keeps the module empty
so ``HasMCPServer`` conformance remains opt-in until Slice 2.11.
"""
