"""Tests for core/security — password hashing."""
from __future__ import annotations

import pytest
from rigpa.core.security import hash_password, verify_password


def test_hash_password_returns_string():
    h = hash_password("mysecret")
    assert isinstance(h, str)
    assert h != "mysecret"


def test_verify_password_correct():
    h = hash_password("correct-horse")
    assert verify_password("correct-horse", h) is True


def test_verify_password_wrong():
    h = hash_password("correct-horse")
    assert verify_password("wrong-horse", h) is False


def test_hash_is_not_deterministic():
    """bcrypt should produce different salts each time."""
    h1 = hash_password("same")
    h2 = hash_password("same")
    assert h1 != h2


def test_empty_password_hashes():
    h = hash_password("")
    assert verify_password("", h) is True
