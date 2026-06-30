"""Tests for ``rigpa.domains.governance.constitution.signing`` (Group H — Slice 1.H1)."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from rigpa.domains.governance.constitution.signing import (
    canonicalize,
    load_private_key,
    load_public_key,
    sign,
    verify,
)

pytestmark = pytest.mark.phase1


# ── canonicalize ──────────────────────────────────────────────────────────


def test_canonicalize_returns_bytes() -> None:
    out = canonicalize({"b": 2, "a": 1})
    assert isinstance(out, bytes)


def test_canonicalize_is_deterministic_under_key_order() -> None:
    a = canonicalize({"b": 2, "a": 1})
    b = canonicalize({"a": 1, "b": 2})
    assert a == b


def test_canonicalize_emits_valid_json() -> None:
    out = canonicalize({"x": [1, 2, 3], "y": "z"})
    parsed = json.loads(out.decode("utf-8"))
    assert parsed == {"x": [1, 2, 3], "y": "z"}


# ── sign / verify round-trip ─────────────────────────────────────────────


@pytest.fixture
def keypair(tmp_path: Path) -> tuple[Path, Path]:
    """Write a fresh Ed25519 keypair to disk and return ``(private_pem, public_pem)``."""
    key = Ed25519PrivateKey.generate()
    priv_pem = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    pub_pem = key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    priv_path = tmp_path / "priv.pem"
    pub_path = tmp_path / "pub.pem"
    priv_path.write_bytes(priv_pem)
    pub_path.write_bytes(pub_pem)
    return priv_path, pub_path


def test_sign_verify_round_trip(keypair: tuple[Path, Path]) -> None:
    priv_path, pub_path = keypair
    private_key = load_private_key(priv_path)
    public_key = load_public_key(pub_path)
    canonical = canonicalize({"hello": "world"})
    sig = sign(canonical, private_key)
    assert verify(canonical, sig, public_key) is True


def test_verify_rejects_tampered_payload(keypair: tuple[Path, Path]) -> None:
    priv_path, pub_path = keypair
    private_key = load_private_key(priv_path)
    public_key = load_public_key(pub_path)
    canonical = canonicalize({"hello": "world"})
    sig = sign(canonical, private_key)
    tampered = canonicalize({"hello": "other"})
    assert verify(tampered, sig, public_key) is False


def test_verify_rejects_garbage_signature(keypair: tuple[Path, Path]) -> None:
    _, pub_path = keypair
    public_key = load_public_key(pub_path)
    canonical = canonicalize({"hello": "world"})
    assert verify(canonical, "not-base64!!", public_key) is False


def test_verify_rejects_signature_of_wrong_length(
    keypair: tuple[Path, Path],
) -> None:
    _, pub_path = keypair
    public_key = load_public_key(pub_path)
    canonical = canonicalize({"hello": "world"})
    # Valid base64url, but only 16 bytes — Ed25519 needs 64.
    short_sig = base64.urlsafe_b64encode(b"\x00" * 16).decode("ascii")
    assert verify(canonical, short_sig, public_key) is False


# ── load_public_key / load_private_key error paths ────────────────────────


def test_load_public_key_rejects_private_pem(keypair: tuple[Path, Path]) -> None:
    priv_path, _ = keypair
    with pytest.raises((TypeError, ValueError)):
        load_public_key(priv_path)


def test_load_private_key_rejects_public_pem(keypair: tuple[Path, Path]) -> None:
    _, pub_path = keypair
    with pytest.raises((TypeError, ValueError)):
        load_private_key(pub_path)


# ── committed pubkey.pem is a real Ed25519 SubjectPublicKeyInfo ───────────


def test_committed_pubkey_is_loadable() -> None:
    from rigpa.domains.governance import constitution as const_pkg

    pubkey_path = Path(const_pkg.__file__).parent / "pubkey.pem"
    assert pubkey_path.exists(), "Group H must commit a pubkey.pem next to signing.py"
    pub = load_public_key(pubkey_path)
    assert pub is not None
