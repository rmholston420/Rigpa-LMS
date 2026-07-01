"""Constitution submodule: Ed25519 JWS signing over JCS canonical JSON.

References:
    - ADR-006 (Constitution signing)
    - ADR-006a (JCS canonical JSON)
    - Phase 1 / Group H / Slice 1.H1
"""

from rigpa.domains.governance.constitution.signing import (
    canonicalize,
    load_private_key,
    load_public_key,
    sign,
    verify,
)

__all__ = [
    "canonicalize",
    "load_private_key",
    "load_public_key",
    "sign",
    "verify",
]
