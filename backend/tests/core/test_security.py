"""Unit tests for rigpa_lms.core.security — password hashing and JWT operations."""
from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi import HTTPException

from rigpa_lms.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


class TestPasswordHashing:
    def test_hash_is_different_from_plaintext(self):
        plain = "MySecret42!"
        hashed = hash_password(plain)
        assert hashed != plain
        assert len(hashed) > 20

    def test_verify_correct_password(self):
        plain = "SuperSecret1"
        hashed = hash_password(plain)
        assert verify_password(plain, hashed) is True

    def test_verify_wrong_password(self):
        hashed = hash_password("correct")
        assert verify_password("wrong", hashed) is False

    def test_same_password_different_hashes(self):
        """bcrypt salt ensures two calls produce different hashes."""
        p = "SamePassword1"
        assert hash_password(p) != hash_password(p)


class TestJWT:
    def test_create_and_decode_round_trip(self):
        token = create_access_token(subject="user-abc")
        payload = decode_access_token(token)
        assert payload["sub"] == "user-abc"

    def test_token_with_extra_claims(self):
        token = create_access_token(subject="u1", extra_claims={"role": "admin"})
        payload = decode_access_token(token)
        assert payload.get("role") == "admin"

    def test_custom_expiry_delta(self):
        token = create_access_token(subject="u2", expires_delta=timedelta(hours=1))
        payload = decode_access_token(token)
        assert payload["sub"] == "u2"

    def test_integer_subject(self):
        token = create_access_token(subject=999)
        payload = decode_access_token(token)
        assert payload["sub"] == "999"

    def test_invalid_token_raises_401(self):
        with pytest.raises(HTTPException) as exc_info:
            decode_access_token("not.a.valid.token")
        assert exc_info.value.status_code == 401

    def test_tampered_token_raises_401(self):
        token = create_access_token(subject="tampered")
        bad = token[:-5] + "xxxxx"
        with pytest.raises(HTTPException) as exc_info:
            decode_access_token(bad)
        assert exc_info.value.status_code == 401
