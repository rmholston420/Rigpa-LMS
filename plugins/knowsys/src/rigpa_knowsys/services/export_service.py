"""Signed vault export/import service (Slice 2.7, spec §4 line 402-426).

Responsibilities
----------------

- ``build_export_envelope`` fetches the requested :class:`Note` rows
  (with tags), optionally the attached :class:`NoteAttachment` rows, projects
  them into :class:`NoteExportItem` / :class:`AttachmentRef` schema objects,
  and returns an *unsigned* :class:`ExportEnvelope`.
- ``sign_envelope`` JCS-canonicalises :meth:`ExportEnvelope.signed_payload`,
  Ed25519-signs it, attaches the base64url signature, and writes one
  :class:`ExportEnvelope` audit row (spec §5 ``notes_export_envelopes``).
- ``verify_envelope_signature`` recomputes the canonical bytes from the
  received envelope and calls
  :func:`rigpa.domains.governance.constitution.signing.verify`.
- ``import_envelope`` runs ``verify_envelope_signature`` and, on success,
  upserts each :class:`NoteExportItem` by SHA-256 content hash of
  ``title || body`` (spec §4 line 409, "dedup by content_hash"). Existing
  matches are counted as ``skipped`` rather than updated to keep import
  idempotent and side-effect-free on unchanged content.

ADR alignment
-------------

- **ADR-006 / ADR-006a**: JCS canonicalisation is the *only* serialisation
  format the signature covers. ``ExportEnvelope.signed_payload`` returns the
  exact dict the JCS bytes are computed over so signer and verifier cannot
  drift.
- **ADR-042 / ADR-043 / ADR-044**: exports are auditable — every successful
  ``sign_envelope`` writes a row into ``notes_export_envelopes`` recording
  ``exported_at``, ``note_count``, ``signature``, and
  ``sha256(canonical_json)``.
- **ADR-007**: no cross-plugin foreign keys are introduced; the audit table
  lives entirely inside the Knowsys schema.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import structlog
from rigpa.domains.governance.constitution.signing import (
    canonicalize,
    sign,
    verify,
)
from sqlalchemy import select

from rigpa_knowsys.models import (
    ExportEnvelope as ExportEnvelopeRow,
)
from rigpa_knowsys.models import (
    Note,
    NoteAttachment,
    NoteTag,
    NoteTagAssoc,
)
from rigpa_knowsys.schemas.export import (
    EXPORT_PRODUCER,
    EXPORT_SCHEMA_VERSION,
    AttachmentRef,
    ExportEnvelope,
    NoteExportItem,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
        Ed25519PublicKey,
    )
    from sqlalchemy.ext.asyncio import AsyncSession

log = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Content hashing (import dedup)
# ---------------------------------------------------------------------------


def compute_export_content_hash(title: str, body: str) -> str:
    r"""Return the deterministic SHA-256 hex used for import-side dedup.

    Format is ``sha256(f"{title}\\n\\n{body}".encode("utf-8"))``. The double
    newline separator matches Markdown convention and avoids collisions
    between titles/bodies that share a prefix.

    Kept as a module-level function so tests can pin exact digests.
    """
    payload = f"{title}\n\n{body}".encode()
    return hashlib.sha256(payload).hexdigest()


# ---------------------------------------------------------------------------
# Fetch → project
# ---------------------------------------------------------------------------


async def _fetch_notes_with_tags(
    session: AsyncSession,
    note_ids: Sequence[uuid.UUID],
) -> list[NoteExportItem]:
    """Return :class:`NoteExportItem` rows for ``note_ids`` (order preserved)."""
    if not note_ids:
        return []

    note_stmt = select(Note).where(Note.id.in_(note_ids))
    note_rows = (await session.execute(note_stmt)).scalars().all()
    notes_by_id: dict[uuid.UUID, Note] = {n.id: n for n in note_rows}

    tag_stmt = (
        select(NoteTagAssoc.note_id, NoteTag.name)
        .join(NoteTag, NoteTag.id == NoteTagAssoc.tag_id)
        .where(NoteTagAssoc.note_id.in_(note_ids))
    )
    tag_rows = (await session.execute(tag_stmt)).all()
    tags_by_note: dict[uuid.UUID, list[str]] = {}
    for note_id, tag_name in tag_rows:
        tags_by_note.setdefault(note_id, []).append(tag_name)
    # Sort tags for deterministic envelope bytes (JCS sorts keys but not lists).
    for note_id in tags_by_note:
        tags_by_note[note_id].sort()

    items: list[NoteExportItem] = []
    for note_id in note_ids:
        note = notes_by_id.get(note_id)
        if note is None:
            # Missing IDs are silently skipped; the caller sees fewer items
            # than requested but no error. Matches ADR-007 no-hard-fail idiom
            # (cf. graph router: "unknown note" is not distinguishable from
            # "no data").
            continue
        items.append(
            NoteExportItem(
                id=note.id,
                title=note.title,
                body=note.body,
                tags=tags_by_note.get(note.id, []),
                created_at=note.created_at,
                updated_at=note.updated_at,
                para_folder=note.para_folder,
            )
        )
    return items


async def _fetch_attachments_for_notes(
    session: AsyncSession,
    note_ids: Sequence[uuid.UUID],
) -> list[AttachmentRef]:
    """Return :class:`AttachmentRef` rows for every attachment on ``note_ids``."""
    if not note_ids:
        return []

    stmt = (
        select(NoteAttachment)
        .where(NoteAttachment.note_id.in_(note_ids))
        .order_by(NoteAttachment.created_at.asc(), NoteAttachment.id.asc())
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [
        AttachmentRef(
            id=row.id,
            note_id=row.note_id,
            filename=row.filename,
            mime_type=row.mime_type,
            size_bytes=row.size_bytes,
            content_hash=row.content_hash,
            storage_path=row.storage_path,
        )
        for row in rows
    ]


# ---------------------------------------------------------------------------
# Build → sign → verify
# ---------------------------------------------------------------------------


async def build_export_envelope(
    session: AsyncSession,
    *,
    note_ids: Sequence[uuid.UUID],
    include_attachments: bool,
    exported_at: datetime | None = None,
) -> ExportEnvelope:
    """Assemble an *unsigned* export envelope for ``note_ids``.

    Signature stays empty until :func:`sign_envelope` runs. Splitting build
    and sign into two calls keeps signing pure (no DB access) so unit tests
    can inject synthetic envelopes.
    """
    notes = await _fetch_notes_with_tags(session, note_ids)
    attachments = (
        await _fetch_attachments_for_notes(session, note_ids) if include_attachments else []
    )
    stamp = exported_at if exported_at is not None else datetime.now(UTC)
    return ExportEnvelope(
        schema_version=EXPORT_SCHEMA_VERSION,
        exported_at=stamp,
        producer=EXPORT_PRODUCER,
        notes=notes,
        attachments=attachments,
        signature="",
    )


async def sign_envelope(
    session: AsyncSession,
    envelope: ExportEnvelope,
    private_key: Ed25519PrivateKey,
) -> ExportEnvelope:
    """Sign ``envelope`` in place and write an audit row.

    Returns a *new* :class:`ExportEnvelope` instance carrying the base64url
    signature; the input object is not mutated (Pydantic ``model_copy``).
    """
    canonical = canonicalize(envelope.signed_payload())
    signature_b64 = sign(canonical, private_key)
    signed = envelope.model_copy(update={"signature": signature_b64})

    envelope_hash = hashlib.sha256(canonical).hexdigest()
    audit = ExportEnvelopeRow(
        exported_at=signed.exported_at,
        note_count=len(signed.notes),
        signature=signature_b64,
        envelope_json_hash=envelope_hash,
    )
    session.add(audit)
    await session.flush()
    log.info(
        "export_envelope_signed",
        note_count=len(signed.notes),
        attachment_count=len(signed.attachments),
        envelope_json_hash=envelope_hash,
    )
    return signed


def verify_envelope_signature(
    envelope: ExportEnvelope,
    public_key: Ed25519PublicKey,
) -> bool:
    """Return ``True`` iff ``envelope.signature`` is valid over the canonical bytes."""
    if not envelope.signature:
        return False
    canonical = canonicalize(envelope.signed_payload())
    return verify(canonical, envelope.signature, public_key)


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------


class ImportSignatureError(ValueError):
    """Raised when :func:`import_envelope` cannot verify the envelope signature."""


async def import_envelope(
    session: AsyncSession,
    envelope: ExportEnvelope,
    public_key: Ed25519PublicKey,
) -> tuple[int, int]:
    """Verify ``envelope`` and upsert its notes.

    Returns ``(imported_count, skipped_count)``. Raises
    :class:`ImportSignatureError` when the signature does not verify — the
    caller is expected to translate that into an HTTP 400.

    Dedup rule (spec §4 line 409): a note is skipped if a :class:`Note` row
    with the same computed ``content_hash`` already exists. ``id`` collisions
    are treated the same way; the receiving vault owns UUID generation and
    envelope-provided IDs are advisory.
    """
    if not verify_envelope_signature(envelope, public_key):
        raise ImportSignatureError("envelope signature failed verification")

    imported = 0
    skipped = 0

    for item in envelope.notes:
        digest = compute_export_content_hash(item.title, item.body)

        # Check for an existing note by either content_hash or id.
        existing_stmt = select(Note.id).where((Note.content_hash == digest) | (Note.id == item.id))
        existing = (await session.execute(existing_stmt)).first()
        if existing is not None:
            skipped += 1
            continue

        new_note = Note(
            id=item.id,
            title=item.title,
            body=item.body,
            para_folder=item.para_folder,
            content_hash=digest,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )
        session.add(new_note)
        imported += 1

    await session.flush()
    log.info(
        "export_envelope_imported",
        imported=imported,
        skipped=skipped,
        total=len(envelope.notes),
    )
    return imported, skipped


__all__ = [
    "ImportSignatureError",
    "build_export_envelope",
    "compute_export_content_hash",
    "import_envelope",
    "sign_envelope",
    "verify_envelope_signature",
]
