"""MCP OAuth-style token minting (ADR-011a).

Mints short-lived JWT bearer tokens used to authenticate Rigpa-LMS callers
against future MCP (Model Context Protocol) servers. The token is symmetric
(HS256) and signed with ``SecretSettings.jwt_secret`` so that the same
deployment can both mint and validate without distributing additional keys.

Payload claims (ADR-011a):
    iss   - issuer; constant ``"rigpa-lms"``.
    sub   - subject; the caller principal (typically a user id).
    aud   - audience; the MCP server identifier the token is bound to.
    scope - space-separated OAuth scopes.
    iat   - issued-at (epoch seconds).
    exp   - expiry (epoch seconds).
    jti   - UUID4 nonce; enables future replay defenses.

References:
    - ADR-011a (MCP token shape)
    - Phase 1 / Group I / Slice 1.I2
"""

from __future__ import annotations

import time
import uuid
from typing import Final

import jwt
from pydantic import BaseModel, ConfigDict, Field

from rigpa.core.secrets import SecretSettings

ISSUER: Final[str] = "rigpa-lms"
"""JWT ``iss`` claim used for every Rigpa-minted MCP token."""

JWT_ALGORITHM: Final[str] = "HS256"
"""Symmetric signing algorithm; matches the secret type in ADR-012."""


class MCPTokenClaims(BaseModel):
    """Validated MCP token payload.

    Pydantic model used as the canonical in-process representation of a
    decoded MCP token. Construction is strict (``extra="forbid"``) so any
    drift in the JWT shape surfaces immediately during decoding instead of
    silently passing unexpected fields downstream.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    iss: str = Field(..., description="Token issuer; must equal 'rigpa-lms'.")
    sub: str = Field(..., min_length=1, description="Caller principal.")
    aud: str = Field(..., min_length=1, description="MCP audience identifier.")
    scope: str = Field(
        default="",
        description="Space-separated OAuth scopes; empty string means no scopes.",
    )
    iat: int = Field(..., description="Issued-at, epoch seconds.")
    exp: int = Field(..., description="Expiry, epoch seconds.")
    jti: str = Field(..., min_length=1, description="UUID4 token id.")

    def scopes(self) -> list[str]:
        """Return the ``scope`` string as a list, dropping empty entries."""
        return [s for s in self.scope.split(" ") if s]


def mint_mcp_token(
    sub: str,
    aud: str,
    scope: list[str],
    secrets: SecretSettings,
    ttl_seconds: int = 3600,
) -> str:
    """Mint an OAuth-style JWT for MCP server authentication.

    Args:
        sub: Caller principal (typically the Rigpa user id).
        aud: Audience - the target MCP server identifier.
        scope: List of OAuth scopes; joined with spaces per RFC 6749 sec 3.3.
        secrets: Decrypted :class:`SecretSettings`; its ``jwt_secret`` signs
            the token.
        ttl_seconds: Token lifetime; must be a positive integer. Defaults to
            one hour, which matches the ADR-011a guidance for interactive
            MCP sessions.

    Returns:
        Compact-serialization JWT string (``header.payload.signature``).

    Raises:
        ValueError: If *sub* / *aud* are empty, *scope* contains an entry
            with a literal space, or *ttl_seconds* is not positive.
    """
    if not sub:
        raise ValueError("sub must be a non-empty principal identifier")
    if not aud:
        raise ValueError("aud must be a non-empty MCP audience identifier")
    if ttl_seconds <= 0:
        raise ValueError("ttl_seconds must be a positive integer")
    for entry in scope:
        if " " in entry:
            raise ValueError(f"scope entries must not contain spaces (got: {entry!r})")

    now = int(time.time())
    payload: dict[str, object] = {
        "iss": ISSUER,
        "sub": sub,
        "aud": aud,
        "scope": " ".join(scope),
        "iat": now,
        "exp": now + ttl_seconds,
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(
        payload,
        secrets.jwt_secret.get_secret_value(),
        algorithm=JWT_ALGORITHM,
    )
