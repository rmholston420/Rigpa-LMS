"""Constitution Ed25519 JWS signing over JCS canonical JSON (ADR-006, ADR-006a).

The constitution is human-authored as ``vNNNN.yaml`` and committed alongside a
JCS-canonicalised JSON copy (``vNNNN.json``) plus a detached Ed25519 signature
(``vNNNN.sig``). All three artefacts travel together and the canonical JSON
is what gets signed and later verified at boot.

This module exposes the small primitive surface used by the
``rigpa-constitution`` CLI and by the eventual amendment workflow that lands
in Phase 10. It deliberately exposes no I/O orchestration beyond the helpers
needed to load Ed25519 keys from PEM bytes.
"""

from __future__ import annotations

import base64
import binascii
from pathlib import Path
from typing import Any

import jcs
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import (
    load_pem_private_key,
    load_pem_public_key,
)


def canonicalize(data: dict[str, Any]) -> bytes:
    """Serialize *data* to JCS canonical JSON bytes (RFC 8785).

    Args:
        data: Constitution payload as a Python dict.

    Returns:
        Canonical UTF-8 JSON bytes suitable for signing.
    """
    result = jcs.canonicalize(data)
    if isinstance(result, str):
        return result.encode("utf-8")
    if isinstance(result, (bytes, bytearray)):
        return bytes(result)
    raise TypeError(f"jcs.canonicalize returned unexpected type {type(result).__name__}")


def sign(canonical_json: bytes, private_key: Ed25519PrivateKey) -> str:
    """Sign *canonical_json* with Ed25519 and return a base64url signature.

    Args:
        canonical_json: JCS canonical JSON bytes (see :func:`canonicalize`).
        private_key: Ed25519 private key loaded via :func:`load_private_key`.

    Returns:
        Detached signature, base64url-encoded ASCII string (no padding strip).
    """
    sig_bytes = private_key.sign(canonical_json)
    return base64.urlsafe_b64encode(sig_bytes).decode("ascii")


def verify(canonical_json: bytes, signature_b64: str, public_key: Ed25519PublicKey) -> bool:
    """Verify a detached Ed25519 signature.

    Args:
        canonical_json: JCS canonical JSON bytes the signature was computed over.
        signature_b64: base64url-encoded signature string (as produced by :func:`sign`).
        public_key: Ed25519 public key loaded via :func:`load_public_key`.

    Returns:
        ``True`` on successful verification, ``False`` otherwise.
    """
    try:
        sig_bytes = base64.urlsafe_b64decode(signature_b64.encode("ascii"))
    except (ValueError, binascii.Error):
        return False
    try:
        public_key.verify(sig_bytes, canonical_json)
    except InvalidSignature:
        return False
    return True


def load_public_key(path: Path) -> Ed25519PublicKey:
    """Load an Ed25519 public key from a PEM file.

    Args:
        path: Filesystem path to a PEM-encoded ``SubjectPublicKeyInfo`` file.

    Returns:
        Parsed :class:`Ed25519PublicKey`.

    Raises:
        TypeError: If the PEM does not encode an Ed25519 public key.
    """
    raw = path.read_bytes()
    key = load_pem_public_key(raw)
    if not isinstance(key, Ed25519PublicKey):
        raise TypeError(f"Expected Ed25519 public key, got {type(key).__name__}")
    return key


def load_private_key(path: Path, password: bytes | None = None) -> Ed25519PrivateKey:
    """Load an Ed25519 private key from a PEM file.

    Args:
        path: Filesystem path to a PEM-encoded ``PrivateKeyInfo`` file.
        password: Optional passphrase if the PEM is encrypted.

    Returns:
        Parsed :class:`Ed25519PrivateKey`.

    Raises:
        TypeError: If the PEM does not encode an Ed25519 private key.
    """
    raw = path.read_bytes()
    key = load_pem_private_key(raw, password=password)
    if not isinstance(key, Ed25519PrivateKey):
        raise TypeError(f"Expected Ed25519 private key, got {type(key).__name__}")
    return key
