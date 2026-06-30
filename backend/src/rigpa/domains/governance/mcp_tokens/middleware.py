"""MCP token decode + FastAPI dependency for audience/scope enforcement.

Used by the future MCP proxy and by any FastAPI route that needs to confirm
the caller presented a valid Rigpa-minted MCP JWT bound to a specific
audience and (optionally) holding a specific scope.

References:
    - ADR-011a (MCP token shape)
    - Phase 1 / Group I / Slice 1.I2
"""

from __future__ import annotations

from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException, status
from pydantic import ValidationError

from rigpa.core.secrets import SecretSettings, load_secrets
from rigpa.domains.governance.mcp_tokens.service import (
    ISSUER,
    JWT_ALGORITHM,
    MCPTokenClaims,
)


class MCPTokenError(Exception):
    """Raised when an MCP JWT fails signature, structural, or policy checks.

    Carries a short ``reason`` code used by the HTTP layer to differentiate
    expired tokens, audience mismatches, and outright malformed tokens
    without leaking signing-secret-aware detail to clients.
    """

    def __init__(self, reason: str, *, message: str | None = None) -> None:
        super().__init__(message or reason)
        self.reason = reason


def _decode_jwt(token: str, secret: str, expected_aud: str) -> dict[str, object]:
    """Wrap PyJWT exceptions in :class:`MCPTokenError`."""
    try:
        return jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],
            audience=expected_aud,
            issuer=ISSUER,
            options={"require": ["iss", "sub", "aud", "iat", "exp", "jti"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise MCPTokenError("expired", message=str(exc)) from exc
    except jwt.InvalidAudienceError as exc:
        raise MCPTokenError("invalid_audience", message=str(exc)) from exc
    except jwt.InvalidIssuerError as exc:
        raise MCPTokenError("invalid_issuer", message=str(exc)) from exc
    except jwt.MissingRequiredClaimError as exc:
        raise MCPTokenError("missing_claim", message=str(exc)) from exc
    except jwt.InvalidTokenError as exc:
        raise MCPTokenError("invalid_token", message=str(exc)) from exc


def decode_mcp_token(
    token: str,
    expected_aud: str,
    secrets: SecretSettings,
    required_scope: str | None = None,
) -> MCPTokenClaims:
    """Decode and validate an MCP JWT.

    Args:
        token: Compact JWT presented by the caller.
        expected_aud: Audience identifier the caller is targeting; the JWT
            ``aud`` claim must equal this value.
        secrets: Source of the HS256 signing secret (``jwt_secret``).
        required_scope: Optional scope that must appear in the JWT ``scope``
            claim. ``None`` skips scope enforcement.

    Returns:
        Validated :class:`MCPTokenClaims`.

    Raises:
        MCPTokenError: For any signature, structural, or policy violation.
            The ``reason`` attribute classifies the failure.
    """
    if not token:
        raise MCPTokenError("missing_token")

    raw = _decode_jwt(token, secrets.jwt_secret.get_secret_value(), expected_aud)
    try:
        claims = MCPTokenClaims.model_validate(raw)
    except ValidationError as exc:
        raise MCPTokenError("invalid_claims", message=str(exc)) from exc

    if required_scope is not None and required_scope not in claims.scopes():
        raise MCPTokenError("insufficient_scope")

    return claims


def require_mcp_token(
    *,
    expected_aud: str,
    required_scope: str | None = None,
) -> object:
    """Build a FastAPI dependency that validates the ``Authorization`` header.

    Usage::

        @router.get("/mcp/echo")
        async def echo(
            claims: MCPTokenClaims = Depends(
                require_mcp_token(expected_aud="echo-server", required_scope="echo:read")
            ),
        ) -> dict[str, str]:
            return {"sub": claims.sub}

    Args:
        expected_aud: Audience the protected route is published as.
        required_scope: Optional scope the token must carry.

    Returns:
        FastAPI dependency callable returning :class:`MCPTokenClaims`.
    """

    async def _dependency(
        authorization: Annotated[str | None, Header(alias="Authorization")] = None,
        secrets: Annotated[SecretSettings, Depends(load_secrets)] = ...,  # type: ignore[assignment]
    ) -> MCPTokenClaims:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="missing bearer token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        token = authorization.split(" ", 1)[1].strip()
        try:
            return decode_mcp_token(
                token,
                expected_aud=expected_aud,
                secrets=secrets,
                required_scope=required_scope,
            )
        except MCPTokenError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=exc.reason,
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

    return _dependency
