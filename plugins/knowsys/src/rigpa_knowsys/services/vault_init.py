"""PARA folder seeding for the Knowsys vault (Slice 2.10).

The PARA method (Projects · Areas · Resources · Archive) is Knowsys's
canonical folder taxonomy. Slice 2.10 delivers a data migration (as opposed
to the schema migration in Slice 2.3) that seeds six top-level folders in
both the vault filesystem and the ``notes`` table:

* ``00-inbox``      — unfiled captures awaiting triage.
* ``10-projects``   — active, time-bounded work with a defined outcome.
* ``20-areas``      — ongoing responsibilities without an end date.
* ``30-resources``  — reference material grouped by topic.
* ``40-archive``    — completed / dormant items retained for provenance.
* ``80-meta``       — plugin-internal notes (tombstones, config, journals).

The service is intentionally idempotent (ADR-046 — data migrations must be
safe to re-run). Both the DB rows and the filesystem directories are
existence-checked before creation, so ``make migrate`` on a fresh database
and every subsequent run converge to the same state.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import select

from rigpa_knowsys.models import Note

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

# Canonical PARA folder names, in the order they should appear when listed.
# The two-digit prefixes (00-, 10-, 20-, 30-, 40-, 80-) preserve ordering in
# filesystem listings and leave gaps (50, 60, 70, 90) for future taxonomies
# without renumbering the existing folders.
PARA_FOLDERS: tuple[str, ...] = (
    "00-inbox",
    "10-projects",
    "20-areas",
    "30-resources",
    "40-archive",
    "80-meta",
)

# Human-readable title stored on each folder ``Note`` row. Kept separate from
# the machine-readable ``para_folder`` slug so the UI can render friendly names
# without parsing the slug.
_FOLDER_TITLES: dict[str, str] = {
    "00-inbox": "Inbox",
    "10-projects": "Projects",
    "20-areas": "Areas",
    "30-resources": "Resources",
    "40-archive": "Archive",
    "80-meta": "Meta",
}


async def seed_para_folders(
    session: AsyncSession,
    vault_path: Path,
) -> list[Note]:
    """Ensure the six PARA folders exist in the DB and on disk.

    Creates a ``Note`` row with ``type='folder'`` for each PARA folder and a
    matching directory under ``vault_path``. Both sides are idempotent: rows
    are only inserted when no existing folder note with the same
    ``para_folder`` slug is found, and ``Path.mkdir(exist_ok=True)`` is used
    for the filesystem side.

    The session is committed inside this function so the seed CLI does not
    need to know about transaction boundaries. Tests that want to inspect
    the session before commit can pass a session bound to a savepoint or
    simply query after the call returns.

    Args:
        session: An open async SQLAlchemy session bound to the Knowsys DB.
        vault_path: Root directory under which the PARA folders will be
            created. Created if it does not already exist.

    Returns:
        The list of ``Note`` rows corresponding to the six PARA folders,
        whether newly inserted or pre-existing. Order matches
        :data:`PARA_FOLDERS`.
    """
    # Ensure the vault root itself exists before we start dropping children
    # into it. ``parents=True`` handles the "fresh install" case where none
    # of the ancestor directories exist yet.
    vault_path.mkdir(parents=True, exist_ok=True)

    # Load any pre-existing folder notes in a single query so the idempotent
    # path does not issue N SELECTs on re-runs.
    existing_stmt = select(Note).where(
        Note.type == "folder",
        Note.para_folder.in_(PARA_FOLDERS),
    )
    existing_result = await session.execute(existing_stmt)
    existing_by_slug: dict[str, Note] = {
        note.para_folder: note for note in existing_result.scalars()
    }

    seeded: list[Note] = []
    newly_created: list[Note] = []
    for slug in PARA_FOLDERS:
        # Filesystem side is idempotent via ``exist_ok=True``.
        (vault_path / slug).mkdir(exist_ok=True)

        note = existing_by_slug.get(slug)
        if note is None:
            note = Note(
                title=_FOLDER_TITLES[slug],
                body="",
                type="folder",
                para_folder=slug,
            )
            session.add(note)
            newly_created.append(note)
        seeded.append(note)

    # Only flush + commit when there is something to persist. This keeps
    # re-runs on an already-seeded DB cheap and avoids gratuitous WAL churn.
    if newly_created:
        await session.flush()
        await session.commit()

    return seeded


__all__ = ["PARA_FOLDERS", "seed_para_folders"]
