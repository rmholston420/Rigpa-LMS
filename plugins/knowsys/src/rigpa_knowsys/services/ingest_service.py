"""Ingest orchestration service (Phase 2 Slice 2.4).

Owns the ``NoteIngestJob`` state machine and the SHA-256 dedup contract.
The HTTP router calls :func:`create_ingest_job` synchronously to persist
the queued job (returning the job id to the client) and then schedules
:func:`run_ingest_pipeline` as a FastAPI ``BackgroundTasks`` unit for the
actual parse → OCR → virus-scan → write → publish pipeline.

State transitions per Slice 2.4 spec line 310::

    QUEUED → PARSING → OCR → VIRUS_SCAN → WRITING → COMPLETED
                 └──────────┴───────────┴──────────┴─→ FAILED (error_detail set)

Design invariants:

* Every state transition writes to ``notes_ingest_jobs`` with an explicit
  commit before advancing, so a crashed backend leaves an inspectable row.
* ``COMPLETED`` and ``FAILED`` are the only terminal states.
* The event ``knowsys.ingest.completed`` is emitted exactly once per
  successful ingest, after the ``Note`` row is committed.
"""

from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import dataclass

import structlog
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_knowsys.models import Note, NoteEmbedding, NoteIngestJob
from rigpa_knowsys.services.document_parser import (
    ParserError,
    ParserNotImplementedError,
    parse_document,
)
from rigpa_knowsys.services.embedding_protocol import EmbeddingService
from rigpa_knowsys.services.events import (
    IngestCompletedPayload,
    publish_ingest_completed,
)
from rigpa_knowsys.services.graph_protocol import GraphClient, NoopGraphClient
from rigpa_knowsys.services.graph_service import (
    resolve_broken_links_for_note,
    resync_note_links,
)
from rigpa_knowsys.services.ocr_stub import run_ocr
from rigpa_knowsys.services.virusscan_hook import (
    VirusScanError,
    scan_bytes,
)

log = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# State constants — single source of truth so tests and callers stay in sync.
# ---------------------------------------------------------------------------

STATE_QUEUED = "QUEUED"
STATE_PARSING = "PARSING"
STATE_OCR = "OCR"
STATE_VIRUS_SCAN = "VIRUS_SCAN"
STATE_WRITING = "WRITING"
STATE_COMPLETED = "COMPLETED"
STATE_FAILED = "FAILED"

TERMINAL_STATES: frozenset[str] = frozenset({STATE_COMPLETED, STATE_FAILED})


# ---------------------------------------------------------------------------
# Public data transfer objects
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class UploadRequest:
    """Immutable snapshot of the parsed multipart upload.

    Keeps the router thin and the service pure (nothing FastAPI-specific
    crosses this boundary).
    """

    file_bytes: bytes
    mime_type: str
    original_filename: str
    virusscan_enabled: bool


@dataclass(frozen=True, slots=True)
class CreateJobResult:
    """Outcome of :func:`create_ingest_job` — used by the router response."""

    job_id: uuid.UUID
    content_hash: str
    dedup_hit: bool
    existing_note_id: uuid.UUID | None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def compute_content_hash(file_bytes: bytes) -> str:
    """Return the lowercase SHA-256 hex digest of ``file_bytes``.

    Isolated so tests can pin known hashes without recomputing them.
    """
    return hashlib.sha256(file_bytes).hexdigest()


async def _find_existing_note_by_hash(session: AsyncSession, content_hash: str) -> uuid.UUID | None:
    """Return the ``Note.id`` matching ``content_hash`` if one exists."""
    stmt = select(Note.id).where(Note.content_hash == content_hash).limit(1)
    result = await session.execute(stmt)
    row = result.first()
    return row[0] if row else None


async def _advance_state(
    session: AsyncSession,
    job: NoteIngestJob,
    new_state: str,
    *,
    error_detail: str | None = None,
) -> None:
    """Commit ``new_state`` (and optional ``error_detail``) onto ``job``.

    Logging is structured so an operator can grep the event stream by
    ``job_id`` and see every hop the pipeline made.
    """
    job.state = new_state
    if error_detail is not None:
        job.error_detail = error_detail
    await session.commit()
    log.debug(
        "knowsys_ingest_state",
        job_id=str(job.id),
        state=new_state,
        error_detail=error_detail,
    )


async def embed_and_store_note(
    session: AsyncSession,
    note: Note,
    embedding_service: EmbeddingService | None,
) -> None:
    """Embed ``note.body`` and upsert its :class:`NoteEmbedding` row (Slice 4.5).

    Populating ``notes_embeddings`` at ingest time is what flips the search
    endpoint from ``degraded=true`` (sparse-only) to ``degraded=false``
    (dense pgvector arm live). Only the dense 768-dim vector is written here;
    ColBERT token embeddings are rerank-only and remain out of scope.

    Graceful-degradation invariants — this function NEVER raises, so a failed
    embedding can never fail an otherwise-successful ingest:

    * ``embedding_service is None`` (no provider bound) → skip + log, no row.
    * Empty / whitespace-only body → skip + log, no row.
    * Any error from ``embed`` or the DB write → log ``embedding_write_failed``
      and continue. The note has already been committed, so search simply
      degrades to sparse for it. The embedding call is attempted *before* any
      session mutation, so a provider outage never poisons the pipeline's
      session state.

    Idempotency: any existing ``NoteEmbedding`` for ``note.id`` is deleted and
    re-inserted (delete-then-insert), so re-ingest / backfill is safe to
    re-run and never duplicates a row.
    """
    if embedding_service is None:
        log.info(
            "knowsys_ingest_embedding_skipped",
            note_id=str(note.id),
            reason="no_embedding_service",
        )
        return

    if not (note.body or "").strip():
        log.info(
            "knowsys_ingest_embedding_skipped",
            note_id=str(note.id),
            reason="empty_body",
        )
        return

    # Attempt the (external) embedding first. A failure here touches nothing
    # in the session, so the pipeline's subsequent COMPLETED commit is safe.
    try:
        vectors = await embedding_service.embed([note.body], workload_hint="indexing")
    except Exception as exc:  # noqa: BLE001 — embedding must never fail ingest.
        log.error(
            "embedding_write_failed",
            note_id=str(note.id),
            error_type=type(exc).__name__,
            error=str(exc),
        )
        return

    vec = list(vectors[0])
    try:
        # Delete-then-insert keeps the write idempotent without ORM-updating a
        # partially-loaded row (which would trigger a sync lazy-load).
        await session.execute(delete(NoteEmbedding).where(NoteEmbedding.note_id == note.id))
        session.add(NoteEmbedding(note_id=note.id, embedding=vec))
        await session.commit()
        log.info("knowsys_ingest_embedding_written", note_id=str(note.id), dim=len(vec))
    except Exception as exc:  # noqa: BLE001 — a DB write failure must not fail ingest.
        await session.rollback()
        log.error(
            "embedding_write_failed",
            note_id=str(note.id),
            error_type=type(exc).__name__,
            error=str(exc),
        )


async def resync_backlinks_for_note(
    session: AsyncSession,
    note: Note,
    graph_client: GraphClient,
) -> None:
    """Write ``note``'s ``[[wikilinks]]`` into ``notes_links`` (Slice 2.6 wiring).

    Mirrors :func:`embed_and_store_note`'s best-effort contract: this function
    NEVER raises, so a wikilink/graph failure can never fail an otherwise
    successful ingest. Two graph-service calls run under one try/except:

    * :func:`resync_note_links` — persists this note's *outgoing* wikilinks as
      ``notes_links`` rows (resolved + broken), so backlink reads for the
      targets it points at start returning this note.
    * :func:`resolve_broken_links_for_note` — back-fills previously-broken links
      from *other* notes that pointed at this note's title, so ingest order
      does not matter (a note linked before its target existed resolves once
      the target lands).

    Neither graph-service function commits internally, so we commit here after
    both mutate ``notes_links``. On any failure we log a structured
    ``knowsys_backlink_resync_failed`` event and continue; the caller advances
    the job to ``COMPLETED`` regardless.
    """
    try:
        await resync_note_links(
            session,
            source_note_id=note.id,
            body=note.body or "",
            graph_client=graph_client,
        )
        await resolve_broken_links_for_note(
            session,
            note_id=note.id,
            title=note.title,
            graph_client=graph_client,
        )
        await session.commit()
        log.info("knowsys_ingest_backlinks_resynced", note_id=str(note.id))
    except Exception as exc:  # noqa: BLE001 — backlinks must never fail ingest.
        await session.rollback()
        log.error(
            "knowsys_backlink_resync_failed",
            note_id=str(note.id),
            error_type=type(exc).__name__,
            error=str(exc),
        )


# ---------------------------------------------------------------------------
# Public API — router calls these two functions.
# ---------------------------------------------------------------------------


async def create_ingest_job(
    session: AsyncSession,
    upload: UploadRequest,
) -> CreateJobResult:
    """Persist a ``QUEUED`` job row and return its id.

    If the SHA-256 already exists in ``notes.content_hash``, the job is
    still created (so the API always returns a job id and clients get
    consistent handling) but marked ``COMPLETED`` immediately, populated
    with the existing ``note_id``. The caller uses :attr:`CreateJobResult.dedup_hit`
    to decide whether to schedule the background pipeline or short-circuit.
    """
    content_hash = compute_content_hash(upload.file_bytes)
    existing_note_id = await _find_existing_note_by_hash(session, content_hash)

    job = NoteIngestJob(
        original_filename=upload.original_filename,
        mime_type=upload.mime_type,
        size_bytes=len(upload.file_bytes),
        content_hash=content_hash,
        state=STATE_QUEUED,
    )
    session.add(job)
    await session.flush()  # populate job.id without releasing the transaction

    if existing_note_id is not None:
        job.note_id = existing_note_id
        job.state = STATE_COMPLETED
        # No error_detail: dedup is a success outcome.
    await session.commit()
    await session.refresh(job)

    return CreateJobResult(
        job_id=job.id,
        content_hash=content_hash,
        dedup_hit=existing_note_id is not None,
        existing_note_id=existing_note_id,
    )


async def run_ingest_pipeline(
    session: AsyncSession,
    job_id: uuid.UUID,
    upload: UploadRequest,
    embedding_service: EmbeddingService | None = None,
    graph_client: GraphClient | None = None,
) -> None:
    """Advance ``job_id`` through the ingest state machine.

    Any raised exception inside a stage is caught, translated to
    ``STATE_FAILED`` with a truncated error message in ``error_detail``,
    and re-logged (never silently swallowed). The event is only emitted
    on the ``COMPLETED`` path.

    Idempotency: if the job is already in a terminal state (e.g. dedup
    short-circuit), we return without touching it.

    ``embedding_service`` (Slice 4.5) is the gnosis-provided embedding
    authority resolved by the router from ``app.state.embedding_service``.
    When present, the note body is embedded and its ``NoteEmbedding`` row
    written after the ``Note`` is committed. It is optional and best-effort:
    a missing or failing service never fails the ingest (see
    :func:`embed_and_store_note`).

    ``graph_client`` (Slice 2.6 wiring) is the backlink graph adapter. The
    router resolves it from ``app.state.graph_client`` when a concrete client
    is bound; otherwise it stays ``None`` and the pipeline defaults to a
    :class:`NoopGraphClient`. The ``notes_links`` rows are written to Postgres
    regardless of the graph client, so the noop is sufficient for backlinks
    (see :func:`resync_backlinks_for_note`). Best-effort: never fails ingest.
    """
    started_wall = time.monotonic()
    job = await session.get(NoteIngestJob, job_id)
    if job is None:
        # A concurrent DELETE (e.g. cleanup job) is the only path here; the
        # router won't schedule the background task for a missing row.
        log.warning("knowsys_ingest_missing_job", job_id=str(job_id))
        return
    if job.state in TERMINAL_STATES:
        log.debug("knowsys_ingest_already_terminal", job_id=str(job.id), state=job.state)
        return

    try:
        # ---- PARSING ----------------------------------------------------
        await _advance_state(session, job, STATE_PARSING)
        try:
            title, body = parse_document(
                file_bytes=upload.file_bytes,
                mime_type=upload.mime_type,
                original_filename=upload.original_filename,
            )
        except ParserNotImplementedError as exc:
            await _advance_state(
                session,
                job,
                STATE_FAILED,
                error_detail=f"parser_not_implemented: {exc}",
            )
            return
        except (ParserError, UnicodeDecodeError) as exc:
            await _advance_state(session, job, STATE_FAILED, error_detail=f"parse_error: {exc}")
            return

        # ---- OCR --------------------------------------------------------
        await _advance_state(session, job, STATE_OCR)
        body = run_ocr(extracted_text=body, mime_type=upload.mime_type)

        # ---- VIRUS_SCAN -------------------------------------------------
        await _advance_state(session, job, STATE_VIRUS_SCAN)
        try:
            scan_bytes(
                file_bytes=upload.file_bytes,
                enabled=upload.virusscan_enabled,
            )
        except VirusScanError as exc:
            await _advance_state(session, job, STATE_FAILED, error_detail=f"virusscan_error: {exc}")
            return

        # ---- WRITING ----------------------------------------------------
        await _advance_state(session, job, STATE_WRITING)
        note = Note(
            title=title,
            body=body,
            content_hash=job.content_hash,
        )
        session.add(note)
        await session.flush()  # populate note.id before we reference it
        job.note_id = note.id
        await session.commit()
        await session.refresh(note)

        # ---- EMBED (Slice 4.5) ------------------------------------------
        # Populate notes_embeddings so /search dense arm goes live
        # (degraded:true → false). Best-effort: never fails the ingest.
        await embed_and_store_note(session, note, embedding_service)

        # ---- BACKLINKS (Slice 2.6 wiring) -------------------------------
        # Extract this note's [[wikilinks]] into notes_links and back-fill
        # any previously-broken links that pointed at this note's title.
        # Best-effort: a wikilink/graph failure never fails the ingest.
        await resync_backlinks_for_note(
            session, note, graph_client if graph_client is not None else NoopGraphClient()
        )

        # ---- COMPLETED --------------------------------------------------
        ingest_duration_ms = int((time.monotonic() - started_wall) * 1000)
        await _advance_state(session, job, STATE_COMPLETED)
        await publish_ingest_completed(
            IngestCompletedPayload(
                job_id=job.id,
                note_id=note.id,
                title=title,
                content_hash=job.content_hash,
                ingest_duration_ms=ingest_duration_ms,
            )
        )
    except Exception as exc:  # noqa: BLE001 — catch-all is deliberate here.
        # Explicit error logging per Slice 2.4 §4 line 312: exception
        # handling must not swallow failures silently.
        log.error(
            "knowsys_ingest_pipeline_error",
            job_id=str(job_id),
            error_type=type(exc).__name__,
            error=str(exc),
        )
        # Best-effort: try to mark FAILED. If the session is broken, we
        # give up and re-raise so the caller (BackgroundTasks) logs it.
        try:
            await _advance_state(
                session,
                job,
                STATE_FAILED,
                error_detail=f"{type(exc).__name__}: {exc}",
            )
        except Exception:  # noqa: BLE001
            log.exception("knowsys_ingest_state_write_failed", job_id=str(job_id))
            raise


__all__ = [
    "STATE_COMPLETED",
    "STATE_FAILED",
    "STATE_OCR",
    "STATE_PARSING",
    "STATE_QUEUED",
    "STATE_VIRUS_SCAN",
    "STATE_WRITING",
    "TERMINAL_STATES",
    "CreateJobResult",
    "UploadRequest",
    "compute_content_hash",
    "create_ingest_job",
    "embed_and_store_note",
    "resync_backlinks_for_note",
    "run_ingest_pipeline",
]
