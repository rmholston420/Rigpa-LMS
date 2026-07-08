from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from rigpa.domains.governance.constitution.signing import canonicalize, sign
from rigpa.domains.governance.constitution.verifier import ConstitutionVerifier


@pytest.fixture
def verifier_keypair(tmp_path: Path) -> tuple[Path, Path]:
    key = Ed25519PrivateKey.generate()
    priv_pem = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    pub_pem = key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    priv = tmp_path / "priv.pem"
    pub = tmp_path / "pub.pem"
    priv.write_bytes(priv_pem)
    pub.write_bytes(pub_pem)
    return priv, pub


def test_valid_signature_passes(verifier_keypair: tuple[Path, Path]) -> None:
    priv, pub = verifier_keypair
    from rigpa.domains.governance.constitution.signing import load_private_key

    verifier = ConstitutionVerifier(pub)
    canonical = canonicalize({"hello": "world"})
    signature = sign(canonical, load_private_key(priv))
    assert verifier.verify(canonical, signature) is True


def test_single_tampered_byte_fails(verifier_keypair: tuple[Path, Path]) -> None:
    priv, pub = verifier_keypair
    from rigpa.domains.governance.constitution.signing import load_private_key

    verifier = ConstitutionVerifier(pub)
    canonical = canonicalize({"hello": "world"})
    signature = sign(canonical, load_private_key(priv))
    tampered = canonical[:-1] + (b"0" if canonical[-1:] != b"0" else b"1")
    assert verifier.verify(tampered, signature) is False


def test_base64url_decoding_error_fails(verifier_keypair: tuple[Path, Path]) -> None:
    _, pub = verifier_keypair
    verifier = ConstitutionVerifier(pub)
    canonical = canonicalize({"hello": "world"})
    assert verifier.verify(canonical, "not-base64!!") is False


def test_public_key_mismatch_fails(tmp_path: Path) -> None:
    key_a = Ed25519PrivateKey.generate()
    key_b = Ed25519PrivateKey.generate()

    priv_a = tmp_path / "a.pem"
    pub_b = tmp_path / "b.pem"
    priv_a.write_bytes(key_a.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
    pub_b.write_bytes(key_b.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))

    from rigpa.domains.governance.constitution.signing import load_private_key

    verifier = ConstitutionVerifier(pub_b)
    canonical = canonicalize({"hello": "world"})
    signature = sign(canonical, load_private_key(priv_a))
    assert verifier.verify(canonical, signature) is False
