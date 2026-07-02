"""``POST /api/v1/knowsys/ingest/upload`` — document upload endpoint (Slice 2.4).

Multipart handler. Validates size and MIME, creates a ``NoteIngestJob``,
short-circuits on dedup hit, otherwise schedules the parse-through-write
pipeline as a FastAPI ``BackgroundTasks`` unit.

Error handling per HTTP semantics:
* ``413 Payload Too Large`` when the upload exceeds ``max_upload_bytes``.
* ``415 Unsupported Media Type`` when the declared MIME is not in the
  Knowsys allow-list.
* ``202 Accepted`` on success (job persisted, background task queued or
  dedup completed synchronously).
"""

from __future__ import annotations

import uuid
from typing import Annotated

import structlog
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Request,
    UploadFile,
)
from pydantic import BaseModel, Field
from rigpa.core.database import get_session
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_knowsys.services.document_parser import ALLOWED_MIME_TYPES
from rigpa_knowsys.services.ingest_service import (
    STATE_COMPLETED,
    STATE_QUEUED,
    UploadRequest,
    create_ingest_job,
    run_ingest_pipeline,
)
from rigpa_knowsys.settings import KnowsysSettings

log = structlog.get_logger(__name__)

# Routers own their own prefix so ``KnowsysPlugin.startup`` can mount at
# the plugin root without duplicating the ``/ingest`` segment.
router = APIRouter(prefix="/ingest", tags=["knowsys:ingest"])


# ---------------------------------------------------------------------------
# Response schema
# ---------------------------------------------------------------------------


class IngestUploadResponse(BaseModel):
    """202 Accepted response payload."""

    job_id: uuid.UUID = Field(
        ...,
        description="ID of the persisted NoteIngestJob. Use for status polls.",
    )
    state: str = Field(
        ...,
        description=(
            "Initial job state. Either ``QUEUED`` (background pipeline will "
            "advance it) or ``COMPLETED`` (SHA-256 dedup hit)."
        ),
    )
    content_hash: str = Field(
        ...,
        description="SHA-256 hex digest of the uploaded bytes.",
    )
    dedup_hit: bool = Field(
        ...,
        description="True when the SHA-256 already existed as a Note.",
    )
    existing_note_id: uuid.UUID | None = Field(
        default=None,
        description=("The ``Note.id`` matched on dedup. Only set when ``dedup_hit`` is true."),
    )


# ---------------------------------------------------------------------------
# Settings dependency — cached per-process, overridable in tests via
# FastAPI's ``dependency_overrides``.
# ---------------------------------------------------------------------------


def get_knowsys_settings() -> KnowsysSettings:
    """Return the shared :class:`KnowsysSettings` instance.

    Not memoised here — pydantic-settings itself reads env once at
    construction and is cheap to re-instantiate. Tests override this
    dependency to inject custom limits without touching real env vars.
    """
    return KnowsysSettings()


# ---------------------------------------------------------------------------
# Route
# ---------------------------------------------------------------------------


@router.post(
    "/upload",
    response_model=IngestUploadResponse,
    status_code=202,
    summary="Upload a document for ingestion",
    description=(
        "Accepts a single multipart file. Validates size (\u2264 "
        "``RIGPA_PLUGIN_KNOWSYS_MAX_UPLOAD_BYTES``) and MIME type "
        "(text/plain, text/markdown, application/pdf, application/epub+zip, "
        "text/html, text/x-org). Returns 202 with the created NoteIngestJob id; "
        "the parse / OCR / virus-scan / write pipeline runs asynchronously."
    ),
    responses={
        202: {"description": "Ingest job created (or dedup short-circuited)."},
        413: {"description": "Uploaded file exceeds max_upload_bytes."},
        415: {"description": "MIME type is not in the Knowsys allow-list."},
    },
)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File(..., description="Document to ingest.")],
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[KnowsysSettings, Depends(get_knowsys_settings)],
) -> IngestUploadResponse:
    """Handle the multipart upload and enqueue an ingest job.

    Note on read ordering: we call ``file.read()`` once (Starlette buffers
    to a temp file for us) and count bytes after the read completes. This
    avoids the naive ``file.size`` attribute which is not populated on all
    Starlette versions. The 50 MiB ceiling makes the full-in-memory read
    safe; scaling past that requires streaming, which is out of scope for
    Slice 2.4 (see spec risk note, line 312).
    """
    # ---- MIME gate (415) -------------------------------------------------
    # UploadFile.content_type may be ``None`` on some clients; treat that
    # as "unspecified" and reject.
    declared_mime = file.content_type or ""
    if declared_mime not in ALLOWED_MIME_TYPES:
        log.info(
            "knowsys_ingest_reject_mime",
            declared_mime=declared_mime,
            filename=file.filename,
        )
        raise HTTPException(
            status_code=415,
            detail=(
                f"MIME type {declared_mime!r} not allowed. Accepted: {sorted(ALLOWED_MIME_TYPES)}."
            ),
        )

    # ---- Read + size gate (413) -----------------------------------------
    file_bytes = await file.read()
    if len(file_bytes) > settings.max_upload_bytes:
        log.info(
            "knowsys_ingest_reject_size",
            size_bytes=len(file_bytes),
            max_bytes=settings.max_upload_bytes,
        )
        raise HTTPException(
            status_code=413,
            detail=(
                f"Upload of {len(file_bytes)} bytes exceeds the "
                f"{settings.max_upload_bytes}-byte limit "
                "(RIGPA_PLUGIN_KNOWSYS_MAX_UPLOAD_BYTES)."
            ),
        )

    # ---- Create job (persist + optional dedup short-circuit) -------------
    upload = UploadRequest(
        file_bytes=file_bytes,
        mime_type=declared_mime,
        original_filename=file.filename or "upload",
        virusscan_enabled=settings.virusscan_enabled,
    )
    result = await create_ingest_job(session, upload)

    if result.dedup_hit:
        log.info(
            "knowsys_ingest_dedup_hit",
            job_id=str(result.job_id),
            existing_note_id=str(result.existing_note_id),
        )
        return IngestUploadResponse(
            job_id=result.job_id,
            state=STATE_COMPLETED,
            content_hash=result.content_hash,
            dedup_hit=True,
            existing_note_id=result.existing_note_id,
        )

    # ---- Schedule background pipeline ------------------------------------
    # Slice 4.5: resolve the embedding provider bound at startup
    # (rigpa.plugins.embedding_wiring stashes it on app.state). Threading it
    # into the pipeline lets ingest populate notes_embeddings so /search runs
    # non-degraded. Absent (provider unbound) → None → embedding is skipped.
    embedding_service = getattr(request.app.state, "embedding_service", None)
    # Slice 2.6 wiring: resolve the backlink graph adapter bound at startup
    # (same app.state seam as embedding_service). When unbound, the pipeline
    # defaults to a NoopGraphClient — notes_links rows persist to Postgres
    # regardless, so backlinks work without a real KuzuDB/Neo4j client.
    graph_client = getattr(request.app.state, "graph_client", None)
    background_tasks.add_task(
        run_ingest_pipeline,
        session,
        result.job_id,
        upload,
        embedding_service,
        graph_client,
    )
    log.info(
        "knowsys_ingest_queued",
        job_id=str(result.job_id),
        size_bytes=len(file_bytes),
        mime_type=declared_mime,
    )
    return IngestUploadResponse(
        job_id=result.job_id,
        state=STATE_QUEUED,
        content_hash=result.content_hash,
        dedup_hit=False,
        existing_note_id=None,
    )


__all__ = ["IngestUploadResponse", "get_knowsys_settings", "router"]
