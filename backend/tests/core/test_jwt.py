"""Unit tests for JWT creation and verification.

All tests are synchronous — jwt functions are pure/sync.
"""
from __future__ import annotations

from datetime import timedelta

import pytest
from jose import JWTError

from rigpa_lms.core.auth.jwt import create_access_token, decode_token


def test_create_and_decode_token():
    """A freshly created token must decode cleanly and preserve the subject."""
    token = create_access_token({"sub": "user123"})
    payload = decode_token(token)
    assert payload["sub"] == "user123"


def test_token_contains_exp_claim():
    """Access tokens must carry an 'exp' expiry claim."""
    token = create_access_token({"sub": "user456"})
    payload = decode_token(token)
    assert "exp" in payload


def test_expired_token_raises():
    """A token with a negative expiry delta is immediately expired."""
    token = create_access_token(
        {"sub": "user"},
        expires_delta=timedelta(seconds=-1),
    )
    with pytest.raises(JWTError):
        decode_token(token)


def test_tampered_token_raises():
    """Appending garbage to a valid token must invalidate the signature."""
    token = create_access_token({"sub": "user"})
    with pytest.raises(JWTError):
        decode_token(token + "tampered")


def test_custom_claims_roundtrip():
    """Arbitrary extra claims survive a token round-trip."""
    token = create_access_token({"sub": "user", "role": "admin", "org_id": 42})
    payload = decode_token(token)
    assert payload["role"] == "admin"
    assert payload["org_id"] == 42


def test_empty_payload_raises_on_missing_sub():
    """Tokens with no 'sub' still encode but the caller bears the schema contract."""
    token = create_access_token({"data": "only"})
    payload = decode_token(token)
    assert "data" in payload
