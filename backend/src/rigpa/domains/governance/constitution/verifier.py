from __future__ import annotations

from pathlib import Path

from rigpa.domains.governance.constitution.signing import load_public_key, verify


class SignatureDecodeError(ValueError):
    pass


class ConstitutionVerifier:
    def __init__(self, pubkey_path: Path | None = None) -> None:
        self.pubkey_path = pubkey_path or Path(__file__).with_name("pubkey.pem")

    def verify(self, canonical_json: bytes, signature_b64: str) -> bool:
        try:
            public_key = load_public_key(self.pubkey_path)
        except Exception as exc:  # pragma: no cover
            raise RuntimeError(f"failed to load public key: {exc}") from exc

        try:
            ok = verify(canonical_json, signature_b64, public_key)
        except Exception as exc:
            raise SignatureDecodeError(str(exc)) from exc
        return ok
