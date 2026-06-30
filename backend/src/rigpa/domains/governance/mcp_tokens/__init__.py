"""MCP OAuth-style token service + audience/scope validation middleware.

References:
    - ADR-011a (MCP token shape)
    - ADR-021 (Cedar — install verification only at this slice)
    - Phase 1 / Group I / Slice 1.I2
"""

from rigpa.domains.governance.mcp_tokens.middleware import (
    MCPTokenError,
    decode_mcp_token,
    require_mcp_token,
)
from rigpa.domains.governance.mcp_tokens.service import (
    MCPTokenClaims,
    mint_mcp_token,
)

__all__ = [
    "MCPTokenClaims",
    "MCPTokenError",
    "decode_mcp_token",
    "mint_mcp_token",
    "require_mcp_token",
]
