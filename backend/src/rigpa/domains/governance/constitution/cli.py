"""``rigpa-constitution`` CLI: canonicalize / sign / verify constitution JSON.

This is the developer-facing entry point used to produce ``vNNNN.json`` (JCS
canonical) from ``vNNNN.yaml`` (human source) and to mint or check the
detached Ed25519 signature ``vNNNN.sig``. The CLI is intentionally minimal:
no YAML conversion, no signature embedding, no key generation. Those concerns
live in the amendment flow (Phase 10) and in operator runbooks.

Subcommands
-----------
``canonicalize INPUT OUTPUT``
    Read JSON from *INPUT*, write JCS canonical JSON to *OUTPUT*.

``sign INPUT OUTPUT [--private-key PATH]``
    Read JCS canonical JSON bytes from *INPUT*, write a base64url-encoded
    Ed25519 detached signature to *OUTPUT*. ``--private-key`` defaults to
    the ``RIGPA_CONSTITUTION_PRIVATE_KEY`` environment variable.

``verify CANONICAL SIGNATURE [--public-key PATH]``
    Verify the signature; exit 0 on success, 1 on failure. ``--public-key``
    defaults to the committed ``pubkey.pem`` next to this module.

All exits are non-zero on any error.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from rigpa.domains.governance.constitution.signing import (
    canonicalize,
    load_private_key,
    load_public_key,
    sign,
    verify,
)

_DEFAULT_PUBKEY = Path(__file__).parent / "pubkey.pem"


def _cmd_canonicalize(args: argparse.Namespace) -> int:
    """Read JSON, write JCS canonical JSON."""
    src = Path(args.input)
    dest = Path(args.output)
    try:
        data = json.loads(src.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: failed to read {src}: {exc}", file=sys.stderr)
        return 2
    canonical = canonicalize(data)
    dest.write_bytes(canonical)
    return 0


def _cmd_sign(args: argparse.Namespace) -> int:
    """Sign canonical JSON, write base64url signature to file."""
    src = Path(args.input)
    dest = Path(args.output)
    private_key_path = args.private_key or os.environ.get("RIGPA_CONSTITUTION_PRIVATE_KEY")
    if not private_key_path:
        print(
            "error: --private-key not provided and " "RIGPA_CONSTITUTION_PRIVATE_KEY is unset",
            file=sys.stderr,
        )
        return 2
    pk_path = Path(private_key_path)
    if not pk_path.exists():
        print(f"error: private key file not found: {pk_path}", file=sys.stderr)
        return 2
    try:
        key = load_private_key(pk_path)
    except (OSError, ValueError, TypeError) as exc:
        print(f"error: failed to load private key: {exc}", file=sys.stderr)
        return 2
    try:
        canonical = src.read_bytes()
    except OSError as exc:
        print(f"error: failed to read {src}: {exc}", file=sys.stderr)
        return 2
    signature_b64 = sign(canonical, key)
    dest.write_text(signature_b64, encoding="ascii")
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    """Verify a detached signature. Exit 0 on success, 1 on failure."""
    canonical_path = Path(args.canonical)
    signature_path = Path(args.signature)
    public_key_path = Path(args.public_key) if args.public_key else _DEFAULT_PUBKEY
    if not public_key_path.exists():
        print(f"error: public key file not found: {public_key_path}", file=sys.stderr)
        return 2
    try:
        public_key = load_public_key(public_key_path)
    except (OSError, ValueError, TypeError) as exc:
        print(f"error: failed to load public key: {exc}", file=sys.stderr)
        return 2
    try:
        canonical = canonical_path.read_bytes()
        signature_b64 = signature_path.read_text(encoding="ascii").strip()
    except OSError as exc:
        print(f"error: failed to read input: {exc}", file=sys.stderr)
        return 2
    ok = verify(canonical, signature_b64, public_key)
    if ok:
        print("OK")
        return 0
    print("FAIL", file=sys.stderr)
    return 1


def build_parser() -> argparse.ArgumentParser:
    """Build the ``rigpa-constitution`` argparse tree."""
    parser = argparse.ArgumentParser(
        prog="rigpa-constitution",
        description=(
            "Canonicalize, sign, and verify Rigpa-LMS constitution documents "
            "(JCS + Ed25519, ADR-006/006a)."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_canon = sub.add_parser("canonicalize", help="Read JSON, write JCS canonical JSON.")
    p_canon.add_argument("input", help="Source JSON file.")
    p_canon.add_argument("output", help="Destination canonical JSON file.")
    p_canon.set_defaults(func=_cmd_canonicalize)

    p_sign = sub.add_parser("sign", help="Sign JCS canonical JSON with Ed25519.")
    p_sign.add_argument("input", help="JCS canonical JSON bytes.")
    p_sign.add_argument("output", help="Destination signature file (.sig).")
    p_sign.add_argument(
        "--private-key",
        default=None,
        help="PEM file path. Defaults to $RIGPA_CONSTITUTION_PRIVATE_KEY.",
    )
    p_sign.set_defaults(func=_cmd_sign)

    p_verify = sub.add_parser("verify", help="Verify a detached Ed25519 signature.")
    p_verify.add_argument("canonical", help="JCS canonical JSON file.")
    p_verify.add_argument("signature", help="Detached signature file (.sig).")
    p_verify.add_argument(
        "--public-key",
        default=None,
        help="PEM file path. Defaults to the committed pubkey.pem.",
    )
    p_verify.set_defaults(func=_cmd_verify)

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Returns process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    func = args.func
    return int(func(args))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
