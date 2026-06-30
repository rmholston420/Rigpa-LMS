"""Unit tests for rigpa_lms.core.auth.jwt — the Layer 3 JWT module."""
from __future__ import annotations

from datetime import timedelta

import pytest
from jose import JWTError

from rigpa_lms.core.auth.jwt import (
    TokenError,
    TokenExpiredError,
    create_access_token,
    decode_access_token,
    decode_token,
    extract_subject,
)


class TestCreateDecodeToken:
    def test_round_trip(self):
        token = create_access_token({"sub": "hello"})
        payload = decode_access_token(token)
        assert payload["sub"] == "hello"

    def test_extra_claims_preserved(self):
        token = create_access_token({"sub": "u1", "role": "admin", "tenant": "acme"})
        payload = decode_access_token(token)
        assert payload["role"] == "admin"
        assert payload["tenant"] == "acme"

    def test_custom_expiry(self):
        token = create_access_token({"sub": "u2"}, expires_delta=timedelta(hours=2))
        payload = decode_access_token(token)
        assert payload["sub"] == "u2"

    def test_invalid_token_raises_token_error(self):
        with pytest.raises(TokenError):
            decode_access_token("garbage.token.value")

    def test_tampered_token_raises_token_error(self):
        token = create_access_token({"sub": "u3"})
        tampered = token[:-4] + "XXXX"
        with pytest.raises(TokenError):
            decode_access_token(tampered)

    def test_decode_token_raises_jwt_error_directly(self):
        """decode_token (low-level) re-raises jose.JWTError, not TokenError."""
        with pytest.raises(JWTError):
            decode_token("not.valid")


class TestExtractSubject:
    def test_returns_sub(self):
        token = create_access_token({"sub": "user-xyz"})
        assert extract_subject(token) == "user-xyz"

    def test_missing_sub_raises_token_error(self):
        token = create_access_token({"no_sub": True})
        with pytest.raises(TokenError, match="sub"):
            extract_subject(token)

    def test_invalid_token_raises_token_error(self):
        with pytest.raises(TokenError):
            extract_subject("bad.token")

    def test_expired_token_raises_token_expired_error(self):
        token = create_access_token({"sub": "u"}, expires_delta=timedelta(seconds=-1))
        with pytest.raises(TokenExpiredError):
            extract_subject(token)
