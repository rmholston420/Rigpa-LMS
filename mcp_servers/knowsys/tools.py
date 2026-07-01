"""Knowsys MCP tool implementations (Slice 2.11).

Each tool is a pure async function that takes a validated Pydantic
input model plus an :class:`sqlalchemy.ext.asyncio.AsyncSession` and
returns a Pydantic output model. Route wiring (JWT gating, input-schema
validation, HTTP surface) lives in :mod:`mcp_servers.knowsys.server`;
this module has zero FastAPI imports so the tool bodies stay unit-
testable and reusable outside the MCP HTTP surface.

Contract (spec §2.11):

- ``search_notes({query, top_k})`` — full-text ``ILIKE`` match over
  ``notes.title``/``notes.body`` returning ``{results: [...]}``. The
  concrete three-vector retrieval pipeline (dense pgvector + tsvector +
  ColBERT rerank) already lives in :mod:`rigpa_knowsys.services.retrieval_service`
  but requires an ``EmbeddingService`` binding that Phase 4 supplies.
  Slice 2.11 therefore uses a portable lexical fallback so the MCP
  contract is exercisable end-to-end on the SQLite test DB and on
  Postgres alike. Scoring is a monotonic function of match position.
- ``create_note({title, body, para_folder, tags})`` — insert a
  ``Note`` (``type='note'``, defaulting ``para_folder`` to ``00-inbox``)
  and upsert every tag, then link via ``notes_tag_associations``.
- ``get_review_queue({})`` — return every ``ReviewCard`` whose
  ``due_date <= today``, ordered by ``due_date`` ascending.
- ``list_tags({prefix})`` — return distinct ``notes_tags.name`` rows
  starting with ``prefix`` (empty prefix ⇒ all tags), sorted.

All queries filter ``Note.deleted_at IS NULL`` (soft-delete tombstones
per §5) so tool callers never see deleted notes.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field
from rigpa_knowsys.models import Note, NoteTag, NoteTagAssoc
from rigpa_knowsys.models.review import ReviewCard
from sqlalchemy import and_, func, or_, select

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


# ---------------------------------------------------------------------------
# Input / output schemas — mirror spec §2.11 data contracts verbatim.
# ---------------------------------------------------------------------------


class SearchNotesInput(BaseModel):
    """Input for ``search_notes``.

    ``top_k`` is bounded (1..50) to prevent unbounded scans; the spec
    does not fix a cap, but 50 matches the retrieval service's default
    fusion window and is comfortable for interactive MCP clients.
    """

    model_config = ConfigDict(extra="forbid")

    query: str = Field(..., min_length=1, max_length=1024)
    top_k: int = Field(..., ge=1, le=50)


class SearchNotesHit(BaseModel):
    """One hit in the ``search_notes`` result envelope."""

    model_config = ConfigDict(extra="forbid")

    note_id: uuid.UUID
    title: str
    snippet: str
    score: float


class SearchNotesOutput(BaseModel):
    """Envelope for ``search_notes``."""

    model_config = ConfigDict(extra="forbid")

    results: list[SearchNotesHit]


class CreateNoteInput(BaseModel):
    """Input for ``create_note``.

    ``para_folder`` defaults to ``00-inbox`` because inbound MCP-created
    notes (e.g. Magi-generated insights, Slice 2.12) land in the inbox
    by design until a human triages them.
    """

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1, max_length=512)
    body: str = Field(default="", max_length=1_000_000)
    para_folder: str = Field(default="00-inbox", min_length=1, max_length=64)
    tags: list[str] = Field(default_factory=list, max_length=64)


class CreateNoteOutput(BaseModel):
    """Envelope for ``create_note``."""

    model_config = ConfigDict(extra="forbid")

    note_id: uuid.UUID


class GetReviewQueueInput(BaseModel):
    """Empty-body input for ``get_review_queue``.

    Kept as a model (not ``dict``) so the JSON schema surfaced to MCP
    clients matches the "no arguments" shape ``{"type":"object","additionalProperties":false}``.
    """

    model_config = ConfigDict(extra="forbid")


class ReviewCardOut(BaseModel):
    """One card in the review-queue envelope."""

    model_config = ConfigDict(extra="forbid")

    card_id: uuid.UUID
    front: str
    back: str
    stability: float
    due_date: date


class GetReviewQueueOutput(BaseModel):
    """Envelope for ``get_review_queue``."""

    model_config = ConfigDict(extra="forbid")

    cards: list[ReviewCardOut]


class ListTagsInput(BaseModel):
    """Input for ``list_tags``.

    Empty prefix returns every tag; the spec omits a cap but tags are
    small and cardinality is bounded by user behaviour, so no ``top_k``.
    """

    model_config = ConfigDict(extra="forbid")

    prefix: str = Field(default="", max_length=128)


class ListTagsOutput(BaseModel):
    """Envelope for ``list_tags``."""

    model_config = ConfigDict(extra="forbid")

    tags: list[str]


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------


_SNIPPET_WINDOW = 160
"""Characters of body context surfaced in a search hit's ``snippet``.

Chosen to match the retrieval service's default preview window so an
MCP consumer sees the same rendering it would from the HTTP search
router.
"""


def _make_snippet(body: str, query: str) -> str:
    """Return a preview of *body* centred on the first ``query`` hit.

    Falls back to a head-slice when the query is not literally present
    (e.g. multi-word queries where the ``ILIKE`` match spans a boundary).
    Case-insensitive on the search token so callers get a stable window
    regardless of how they typed the query.
    """
    if not body:
        return ""
    lowered = body.lower()
    idx = lowered.find(query.lower())
    if idx < 0:
        return body[:_SNIPPET_WINDOW]
    start = max(0, idx - _SNIPPET_WINDOW // 2)
    return body[start : start + _SNIPPET_WINDOW]


async def search_notes(
    session: AsyncSession,
    payload: SearchNotesInput,
) -> SearchNotesOutput:
    """Lexical ``ILIKE`` match over ``notes.title``/``notes.body``.

    Rationale for the lexical fallback: the production retrieval
    pipeline (dense pgvector + tsvector + ColBERT rerank, Slice 2.5)
    requires an ``EmbeddingService`` binding not present until Phase 4.
    The MCP contract still needs to return real results in Phase 2, so
    Slice 2.11 uses a portable substring match that runs on the same
    SQLite test DB as the rest of the suite and — critically — has the
    same envelope shape as the future vector-backed path. Swapping to
    the real ``retrieval_service`` in Phase 4 is a one-line change
    inside this function.
    """
    like_expr = f"%{payload.query}%"
    stmt = (
        select(Note)
        .where(
            and_(
                Note.deleted_at.is_(None),
                Note.type != "folder",
                or_(Note.title.ilike(like_expr), Note.body.ilike(like_expr)),
            )
        )
        .order_by(Note.created_at.desc())
        .limit(payload.top_k)
    )
    rows = list((await session.execute(stmt)).scalars())
    hits = [
        SearchNotesHit(
            note_id=row.id,
            title=row.title,
            snippet=_make_snippet(row.body, payload.query),
            # Monotonic score derived from rank so callers see a stable
            # ordering signal. Vector rerank will replace this with a
            # true similarity score in Phase 4.
            score=round(1.0 - (i / max(payload.top_k, 1)), 6),
        )
        for i, row in enumerate(rows)
    ]
    return SearchNotesOutput(results=hits)


async def create_note(
    session: AsyncSession,
    payload: CreateNoteInput,
) -> CreateNoteOutput:
    """Insert a ``Note`` and upsert tag rows + associations.

    The note is created with ``type='note'`` unconditionally — the
    ``INSIGHT`` type used by Slice 2.12 goes through the event handler,
    not this MCP path, so MCP-created notes always look like human
    entries. ``para_folder`` is normalized: an empty string is coerced
    to ``00-inbox`` so we never let the DB default fire on a caller
    that explicitly passed ``""``.
    """
    now = datetime.now(UTC)
    folder = payload.para_folder or "00-inbox"
    note = Note(
        id=uuid.uuid4(),
        title=payload.title,
        body=payload.body,
        type="note",
        para_folder=folder,
        created_at=now,
        updated_at=now,
    )
    session.add(note)
    # Flush so ``note.id`` is stable for the association rows below.
    await session.flush()

    for raw_tag in payload.tags:
        tag_name = raw_tag.strip()
        if not tag_name:
            continue
        existing = (
            await session.execute(select(NoteTag).where(NoteTag.name == tag_name))
        ).scalar_one_or_none()
        if existing is None:
            existing = NoteTag(id=uuid.uuid4(), name=tag_name, created_at=now)
            session.add(existing)
            await session.flush()
        session.add(NoteTagAssoc(note_id=note.id, tag_id=existing.id))

    await session.commit()
    await session.refresh(note)
    return CreateNoteOutput(note_id=note.id)


async def get_review_queue(
    session: AsyncSession,
    payload: GetReviewQueueInput,  # noqa: ARG001 — kept for schema symmetry
) -> GetReviewQueueOutput:
    """Return every ``ReviewCard`` with ``due_date <= today``.

    Ordering is ``due_date`` ascending then ``created_at`` ascending so
    the oldest overdue card surfaces first. FSRS state is not filtered
    here — cards in every state (``NEW``/``LEARNING``/``REVIEW``/
    ``RELEARNING``) show up in the queue when due. Clients that want to
    scope by state can filter client-side; a future slice can add a
    query param without breaking the current envelope.
    """
    today = date.today()
    stmt = (
        select(ReviewCard)
        .where(ReviewCard.due_date <= today)
        .order_by(ReviewCard.due_date.asc(), ReviewCard.created_at.asc())
    )
    rows = list((await session.execute(stmt)).scalars())
    cards = [
        ReviewCardOut(
            card_id=row.id,
            front=row.front,
            back=row.back,
            stability=row.stability,
            due_date=row.due_date,
        )
        for row in rows
    ]
    return GetReviewQueueOutput(cards=cards)


async def list_tags(
    session: AsyncSession,
    payload: ListTagsInput,
) -> ListTagsOutput:
    """Return distinct tag names starting with ``prefix``.

    Prefix matching is case-insensitive via ``lower(name) LIKE lower(prefix)%``
    so consumer UIs get a stable list regardless of how the underlying
    tags were canonicalised at insert time.
    """
    stmt = select(NoteTag.name)
    if payload.prefix:
        like_expr = f"{payload.prefix.lower()}%"
        stmt = stmt.where(func.lower(NoteTag.name).like(like_expr))
    stmt = stmt.order_by(NoteTag.name.asc())
    rows = list((await session.execute(stmt)).scalars())
    return ListTagsOutput(tags=rows)


__all__ = [
    "CreateNoteInput",
    "CreateNoteOutput",
    "GetReviewQueueInput",
    "GetReviewQueueOutput",
    "ListTagsInput",
    "ListTagsOutput",
    "ReviewCardOut",
    "SearchNotesHit",
    "SearchNotesInput",
    "SearchNotesOutput",
    "create_note",
    "get_review_queue",
    "list_tags",
    "search_notes",
]
