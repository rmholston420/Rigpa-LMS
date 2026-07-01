"""Signed export / import HTTP surface (Slice 2.7, spec §4 line 402-426).

Endpoints
---------

- ``POST /api/v1/knowsys/export`` — accepts ``{note_ids, include_attachments}``,
  returns a signed :class:`ExportEnvelope`.
- ``POST /api/v1/knowsys/import`` — accepts an :class:`ExportEnvelope`,
  verifies its Ed25519 signature against the constitution public key, and
  upserts the enclosed notes (dedup by content_hash).

Key injection (ADR-012)
-----------------------

The concrete constitution keypair is loaded from the paths named by
``$RIGPA_CONSTITUTION_PRIVATE_KEY`` and ``$RIGPA_CONSTITUTION_PUBLIC_KEY``,
matching the CLI convention in
``rigpa.domains.governance.constitution.cli``. The router exposes two
FastAPI dependency callables — :func:`get_constitution_private_key` and
:func:`get_constitution_public_key` — so tests can override them via
``app.dependency_overrides`` without touching the environment.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated

import structlog
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from fastapi import APIRouter, Depends, HTTPException, status
from rigpa.core.database import get_session
from rigpa.domains.governance.constitution.signing import (
    load_private_key,
    load_public_key,
)
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_knowsys.schemas.export import (
    ExportEnvelope,
    ExportRequest,
    ImportResponse,
)
from rigpa_knowsys.services.export_service import (
    ImportSignatureError,
    build_export_envelope,
    import_envelope,
    sign_envelope,
)

log = structlog.get_logger(__name__)

router = APIRouter(tags=["knowsys-export"])


# ---------------------------------------------------------------------------
# Key providers (overridable via app.dependency_overrides in tests)
# ---------------------------------------------------------------------------


_PRIVATE_KEY_ENV = "RIGPA_CONSTITUTION_PRIVATE_KEY"
_PUBLIC_KEY_ENV = "RIGPA_CONSTITUTION_PUBLIC_KEY"
# routers/export.py sits at
# plugins/knowsys/src/rigpa_knowsys/routers/export.py so five parents up is
# the repo root; the committed constitution pubkey lives under backend/.
_DEFAULT_PUBLIC_KEY = (
    Path(__file__).resolve().parents[5]
    / "backend"
    / "src"
    / "rigpa"
    / "domains"
    / "governance"
    / "constitution"
    / "pubkey.pem"
)


def get_constitution_private_key() -> Ed25519PrivateKey:
    """Load the constitution private key from ``$RIGPA_CONSTITUTION_PRIVATE_KEY``.

    Raises HTTP 503 when the variable is unset — matching the "degraded
    dependency" convention used elsewhere in Knowsys (e.g. embedding
    service). Tests always override this dependency.
    """
    priv_path = os.environ.get(_PRIVATE_KEY_ENV)
    if not priv_path:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"{_PRIVATE_KEY_ENV} is not set; cannot sign export envelopes.",
        )
    return load_private_key(Path(priv_path))


def get_constitution_public_key() -> Ed25519PublicKey:
    """Load the constitution public key.

    Uses ``$RIGPA_CONSTITUTION_PUBLIC_KEY`` when present, otherwise falls
    back to the committed ``pubkey.pem`` inside the governance domain.
    """
    pub_path = os.environ.get(_PUBLIC_KEY_ENV)
    path = Path(pub_path) if pub_path else _DEFAULT_PUBLIC_KEY
    if not path.exists():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Constitution public key not found at {path}.",
        )
    return load_public_key(path)


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


@router.post(
    "/export",
    response_model=ExportEnvelope,
    summary="Return a signed vault-export envelope for the requested notes.",
    responses={
        200: {"description": "Envelope built and signed."},
        503: {"description": "Signing key unavailable."},
    },
)
async def export_notes(
    request: ExportRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    private_key: Annotated[Ed25519PrivateKey, Depends(get_constitution_private_key)],
) -> ExportEnvelope:
    """Build → sign → return the envelope; also writes an audit row."""
    envelope = await build_export_envelope(
        session,
        note_ids=request.note_ids,
        include_attachments=request.include_attachments,
    )
    signed = await sign_envelope(session, envelope, private_key)
    await session.commit()
    return signed


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------


@router.post(
    "/import",
    response_model=ImportResponse,
    summary="Verify and import a signed export envelope.",
    responses={
        200: {"description": "Envelope verified and notes upserted."},
        400: {"description": "Envelope signature failed verification."},
        503: {"description": "Verification key unavailable."},
    },
)
async def import_notes(
    envelope: ExportEnvelope,
    session: Annotated[AsyncSession, Depends(get_session)],
    public_key: Annotated[Ed25519PublicKey, Depends(get_constitution_public_key)],
) -> ImportResponse:
    """Verify the envelope signature, upsert notes, and return counts."""
    try:
        imported, skipped = await import_envelope(session, envelope, public_key)
    except ImportSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    await session.commit()
    return ImportResponse(imported=imported, skipped=skipped)


__all__ = [
    "get_constitution_private_key",
    "get_constitution_public_key",
    "router",
]
