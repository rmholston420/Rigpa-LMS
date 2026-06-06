"""
rigpa.core.auth.jwt — JWT encode/decode via python-jose.

HS256  (default): symmetric — single secret key.
RS256  (production multi-machine): asymmetric — private.pem signs,
       public.pem verifies on consuming services.

NEVER hand-roll JWT parsing.  All operations go through jose.jwt.
See docs/JWT_RS256_UPGRADE.md for RS256 production setup.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError

from rigpa.core.config import settings


class TokenError(Exception):
    """Raised when a token cannot be decoded or is invalid."""


class TokenExpiredError(TokenError):
    """Raised when a valid token has expired."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _signing_key() -> str:
    """Return the active signing/verifying key.

    For HS256  → secret_key string.
    For RS256  → private key PEM (sign) or public key PEM (verify).
    The key content must be set in the .env SECRET_KEY variable.
    See docs/JWT_RS256_UPGRADE.md for RS256 production setup.
    """
    return settings.secret_key


def create_access_token(
    subject: str,
    extra_claims: dict[str, Any] | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token.

    Args:
        subject: The ``sub`` claim — typically a user ID string.
        extra_claims: Additional payload claims merged into the token.
        expires_delta: Override default expiry window.

    Returns:
        Encoded JWT string.
    """
    now = datetime.now(tz=timezone.utc)
    delta = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    expire = now + delta

    payload: dict[str, Any] = {
        "sub": subject,
        "iat": now,
        "exp": expire,
        "type": "access",
    }
    if extra_claims:
        payload.update(extra_claims)

    return jwt.encode(payload, _signing_key(), algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token.

    Args:
        token: Raw JWT string from the Authorization header.

    Returns:
        Decoded payload dict.

    Raises:
        TokenExpiredError: Token signature is valid but has expired.
        TokenError: Token is malformed, signature invalid, or any other
                    jose error.
    """
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            _signing_key(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat"]},
        )
    except ExpiredSignatureError as exc:
        raise TokenExpiredError("Access token has expired") from exc
    except JWTError as exc:
        raise TokenError(f"Invalid token: {exc}") from exc

    if payload.get("type") != "access":
        raise TokenError("Token type mismatch — expected 'access'")

    return payload


def extract_subject(token: str) -> str:
    """Convenience: decode token and return the ``sub`` claim.

    Raises:
        TokenError / TokenExpiredError on failure.
    """
    payload = decode_access_token(token)
    sub = payload.get("sub")
    if not sub or not isinstance(sub, str):
        raise TokenError("Token missing or invalid 'sub' claim")
    return sub
