"""
rigpa_lms.core.auth.jwt — JWT encode/decode via python-jose.

HS256  (default): symmetric — single secret key.
RS256  (production multi-machine): asymmetric — private.pem signs,
       public.pem verifies on consuming services.

NEVER hand-roll JWT parsing.  All operations go through jose.jwt.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError

from rigpa_lms.core.config import settings


class TokenError(Exception):
    """Raised when a token cannot be decoded or is invalid."""


class TokenExpiredError(TokenError):
    """Raised when a valid token has expired."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _signing_key() -> str:
    return settings.secret_key


def create_access_token(
    data: dict[str, Any],
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token.

    Args:
        data: Payload dict.  Must contain ``sub`` for standard usage.
              Any key/value pairs are included verbatim.
        expires_delta: Override default expiry window.

    Returns:
        Encoded JWT string.

    Example::

        token = create_access_token({"sub": "user123"})
        token = create_access_token({"sub": "user", "role": "admin"})
    """
    now = datetime.now(tz=timezone.utc)
    delta = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    expire = now + delta

    payload: dict[str, Any] = dict(data)
    payload.setdefault("iat", now)
    payload["exp"] = expire

    return jwt.encode(payload, _signing_key(), algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT token.  Raises ``JWTError`` on failure.

    This is the low-level function used by tests.  It re-raises jose
    ``JWTError`` directly so tests can do ``pytest.raises(JWTError)``.

    For internal middleware use ``decode_access_token`` which maps to
    the typed ``TokenError`` hierarchy.
    """
    return jwt.decode(
        token,
        _signing_key(),
        algorithms=[settings.jwt_algorithm],
    )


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
        payload: dict[str, Any] = decode_token(token)
    except ExpiredSignatureError as exc:
        raise TokenExpiredError("Access token has expired") from exc
    except JWTError as exc:
        raise TokenError(f"Invalid token: {exc}") from exc
    return payload


def extract_subject(token: str) -> str:
    """Convenience: decode token and return the ``sub`` claim.

    Raises:
        TokenError / TokenExpiredError on failure.
    """
    try:
        payload = decode_access_token(token)
    except TokenError:
        raise
    sub = payload.get("sub")
    if not sub or not isinstance(sub, str):
        raise TokenError("Token missing or invalid 'sub' claim")
    return sub
