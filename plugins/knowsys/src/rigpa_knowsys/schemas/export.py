"""Export-envelope Pydantic contracts (Slice 2.7, spec §4 line 402-426).

The vault export envelope is a JCS-canonicalisable JSON document signed with
the constitution Ed25519 key (ADR-006, ADR-006a). The signature covers a
deterministic subset of the envelope body — every field except the
``signature`` itself — so that ``sign(canonicalize(payload))`` and
``verify(canonicalize(payload), signature)`` are exact inverses regardless of
Python dict ordering.

Design notes
------------

- All datetimes are timezone-aware UTC. Pydantic renders them as ISO-8601
  strings via ``model_dump(mode="json")`` before JCS serialisation, so the
  canonical form never carries native ``datetime`` objects.
- UUIDs are rendered as canonical hex strings by ``mode="json"``.
- ``schema_version`` is a monotonic string; readers must reject unknown
  versions rather than best-effort parsing.
- The ``signature`` field is *appended* after signing; producers must build
  the unsigned payload, JCS-serialise it, sign, and only then attach the
  base64url signature to the envelope.

The exact list of signed fields is exported as ``EXPORT_SIGNED_FIELDS`` so
service code and tests agree on the wire contract without duplicating
literals.
"""

from __future__ import annotations

import uuid  # noqa: TC003 — Pydantic requires runtime access to resolve model forward refs.
from datetime import datetime  # noqa: TC003 — same reason as uuid above.

from pydantic import BaseModel, ConfigDict, Field

EXPORT_SCHEMA_VERSION = "1.0"
"""Current envelope schema version (spec §4 line 407)."""

EXPORT_PRODUCER = "rigpa-knowsys"
"""Static producer identifier written into every envelope (spec §4 line 407)."""

EXPORT_SIGNED_FIELDS: tuple[str, ...] = (
    "schema_version",
    "exported_at",
    "producer",
    "notes",
    "attachments",
)
"""Ordered tuple of envelope fields the Ed25519 signature covers.

The order does not matter for JCS (which sorts keys), but the tuple is the
single source of truth for which fields participate in the signed payload —
any drift between service and tests would be caught by
``test_tampered_envelope_signature_fails``.
"""


# ---------------------------------------------------------------------------
# Envelope body
# ---------------------------------------------------------------------------


class NoteExportItem(BaseModel):
    """One note projected into the export envelope (spec §4 line 408).

    Field set matches the spec exactly; ``content_hash`` is intentionally
    omitted from the wire contract but re-derived by the importer for dedup.
    """

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    title: str
    body: str
    tags: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    para_folder: str


class AttachmentRef(BaseModel):
    """Reference-only attachment record.

    The envelope carries filesystem-style metadata; binary bytes are *not*
    inlined (attachments can exceed 2 GiB per ``NoteAttachment``). Importers
    are expected to fetch bytes out-of-band from ``storage_path``.
    """

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    note_id: uuid.UUID
    filename: str
    mime_type: str
    size_bytes: int
    content_hash: str
    storage_path: str


class ExportEnvelope(BaseModel):
    """Signed vault-export envelope (spec §4 line 407).

    Signature is base64url(Ed25519(JCS({schema_version, exported_at, producer,
    notes, attachments}))). The importer reconstructs the same payload dict
    from the received envelope, JCS-canonicalises it, and verifies against the
    constitution public key.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default=EXPORT_SCHEMA_VERSION)
    exported_at: datetime
    producer: str = Field(default=EXPORT_PRODUCER)
    notes: list[NoteExportItem] = Field(default_factory=list)
    attachments: list[AttachmentRef] = Field(default_factory=list)
    signature: str = Field(
        default="",
        description=(
            "Base64url Ed25519 signature over "
            "JCS({schema_version, exported_at, producer, notes, attachments})."
        ),
    )

    def signed_payload(self) -> dict[str, object]:
        """Return the exact dict the signature covers.

        The signer and verifier both call this method to guarantee bit-exact
        agreement on the JCS input; the ``signature`` field is deliberately
        excluded.
        """
        return {field: self.model_dump(mode="json")[field] for field in EXPORT_SIGNED_FIELDS}


# ---------------------------------------------------------------------------
# Request / response envelopes
# ---------------------------------------------------------------------------


class ExportRequest(BaseModel):
    """``POST /api/v1/knowsys/export`` request body (spec §4 line 404)."""

    model_config = ConfigDict(extra="forbid")

    note_ids: list[uuid.UUID] = Field(default_factory=list)
    include_attachments: bool = False


class ImportResponse(BaseModel):
    """``POST /api/v1/knowsys/knowsys/import`` response payload."""

    model_config = ConfigDict(extra="forbid")

    imported: int = Field(description="Number of notes inserted or updated.")
    skipped: int = Field(
        default=0,
        description="Notes skipped because an existing content_hash already matched.",
    )


__all__ = [
    "EXPORT_PRODUCER",
    "EXPORT_SCHEMA_VERSION",
    "EXPORT_SIGNED_FIELDS",
    "AttachmentRef",
    "ExportEnvelope",
    "ExportRequest",
    "ImportResponse",
    "NoteExportItem",
]
