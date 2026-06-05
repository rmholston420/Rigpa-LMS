"""
rigpa.core.auth.jwt — JWT token creation and verification.

All tokens are signed with HMAC-SHA256 (HS256) by default.
The secret key and algorithm come from ``rigpa.core.config.settings``.

Never use ``datetime.utcnow()`` — always use ``datetime.now(timezone.utc)``
so tokens carry timezone-aware datetimes.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError

from rigpa.core.config import settings

__all__ = [
    "create_access_token",
    "decode_token",
    "JWTError",
    "ExpiredSignatureError",
]


def create_access_token(
    data: dict[str, Any],
    expires_delta: timedelta | None = None,
) -> str:
    """
    Create a signed JWT access token.

    Args:
        data:          Claims to embed. ``sub`` should be the user identifier.
        expires_delta: Override default expiry. Defaults to
                       ``settings.access_token_expire_minutes``.

    Returns:
        Encoded JWT string.
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.access_token_expire_minutes)
    )
    to_encode["exp"] = expire
    to_encode["iat"] = datetime.now(timezone.utc)

    return jwt.encode(
        to_encode,
        settings.secret_key,
        algorithm=settings.jwt_algorithm,
    )


def decode_token(token: str) -> dict[str, Any]:
    """
    Decode and verify a JWT token.

    Args:
        token: The raw JWT string (without the ``Bearer `` prefix).

    Returns:
        Decoded claims dict.

    Raises:
        ``jose.JWTError`` (or subclass) if the token is invalid or expired.
    """
    return jwt.decode(
        token,
        settings.secret_key,
        algorithms=[settings.jwt_algorithm],
    )
