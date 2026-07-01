"""Tests for ``rigpa-constitution`` CLI (Group H — Slice 1.H1)."""

from __future__ import annotations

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

from rigpa.domains.governance.constitution.cli import main

pytestmark = pytest.mark.phase1


@pytest.fixture
def cli_keypair(tmp_path: Path) -> tuple[Path, Path]:
    """Write a fresh Ed25519 keypair to disk and return ``(private, public)`` paths."""
    key = Ed25519PrivateKey.generate()
    priv_pem = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    pub_pem = key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    priv = tmp_path / "test_priv.pem"
    pub = tmp_path / "test_pub.pem"
    priv.write_bytes(priv_pem)
    pub.write_bytes(pub_pem)
    return priv, pub


def test_cli_help_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "canonicalize" in out
    assert "sign" in out
    assert "verify" in out


def test_cli_canonicalize_sign_verify_roundtrip(
    tmp_path: Path, cli_keypair: tuple[Path, Path]
) -> None:
    priv, pub = cli_keypair
    src = tmp_path / "src.json"
    src.write_text(json.dumps({"b": 2, "a": 1}), encoding="utf-8")
    canonical = tmp_path / "canonical.json"
    sig = tmp_path / "out.sig"

    assert main(["canonicalize", str(src), str(canonical)]) == 0
    assert canonical.exists()

    assert (
        main(
            [
                "sign",
                str(canonical),
                str(sig),
                "--private-key",
                str(priv),
            ]
        )
        == 0
    )
    assert sig.exists()

    assert (
        main(
            [
                "verify",
                str(canonical),
                str(sig),
                "--public-key",
                str(pub),
            ]
        )
        == 0
    )


def test_cli_verify_fails_on_tampered_canonical(
    tmp_path: Path, cli_keypair: tuple[Path, Path]
) -> None:
    priv, pub = cli_keypair
    src = tmp_path / "src.json"
    src.write_text(json.dumps({"k": "original"}), encoding="utf-8")
    canonical = tmp_path / "canonical.json"
    sig = tmp_path / "out.sig"
    assert main(["canonicalize", str(src), str(canonical)]) == 0
    assert main(["sign", str(canonical), str(sig), "--private-key", str(priv)]) == 0

    # Tamper with the canonical bytes after signing.
    canonical.write_bytes(canonical.read_bytes() + b" ")
    rc = main(["verify", str(canonical), str(sig), "--public-key", str(pub)])
    assert rc == 1


def test_cli_sign_missing_private_key_returns_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("RIGPA_CONSTITUTION_PRIVATE_KEY", raising=False)
    canonical = tmp_path / "canonical.json"
    canonical.write_bytes(b'{"k":"v"}')
    sig = tmp_path / "out.sig"
    rc = main(["sign", str(canonical), str(sig)])
    assert rc == 2


def test_cli_sign_honors_env_private_key(
    tmp_path: Path,
    cli_keypair: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    priv, pub = cli_keypair
    src = tmp_path / "src.json"
    src.write_text('{"a":1}', encoding="utf-8")
    canonical = tmp_path / "canonical.json"
    sig = tmp_path / "out.sig"
    assert main(["canonicalize", str(src), str(canonical)]) == 0
    monkeypatch.setenv("RIGPA_CONSTITUTION_PRIVATE_KEY", str(priv))
    assert main(["sign", str(canonical), str(sig)]) == 0
    assert main(["verify", str(canonical), str(sig), "--public-key", str(pub)]) == 0


def test_cli_canonicalize_rejects_bad_json(tmp_path: Path) -> None:
    src = tmp_path / "bad.json"
    src.write_text("not json", encoding="utf-8")
    dest = tmp_path / "out.json"
    rc = main(["canonicalize", str(src), str(dest)])
    assert rc == 2
