"""Seed the ``axioms`` table from on-disk GUTOE concept YAML files.

Walks the ``concepts/`` tree, parses each ``*.v*.yaml`` payload, and
upserts a row keyed by URN into the :class:`rigpa.domains.gutoe.models.Axiom`
table. Idempotent: re-running updates ``content``, ``namespace``, ``slug``,
``version`` on existing URNs and inserts only the missing ones.

The seeder is invoked by the kernel boot guard on first start; an
operational tool can also call :func:`seed_axioms` directly.

References:
    - ADR-015 (GUTOE URN addressing)
    - Phase 1 / Group C / Slice 1.C1 (Axiom ORM model)
    - Phase 1 / Group H / Slice 1.H2 (this seeder)
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.domains.gutoe.concepts import iter_concept_files, parse_urn
from rigpa.domains.gutoe.models import Axiom


def _payload_from_file(path: Path) -> dict[str, Any]:
    """Read and validate a single concept YAML file.

    Args:
        path: Absolute path to a ``*.v*.yaml`` concept file.

    Returns:
        Parsed YAML body as a dict, guaranteed to contain a ``urn`` key.

    Raises:
        ValueError: If the file does not parse to a dict, or is missing ``urn``.
    """
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(
            f"Concept file {path} did not parse to a YAML mapping; " f"got {type(loaded).__name__}"
        )
    if "urn" not in loaded:
        raise ValueError(f"Concept file {path} is missing required key 'urn'")
    return loaded


async def seed_axioms(session: AsyncSession, root: Path | None = None) -> tuple[int, int]:
    """Insert or update every on-disk axiom into the ``axioms`` table.

    Args:
        session: Open async SQLAlchemy session bound to the rigpa DB.
        root: Optional override for the concepts root directory. Used by tests
            and tooling; production callers pass ``None``.

    Returns:
        ``(inserted, updated)`` row counts.
    """
    inserted = 0
    updated = 0
    for path in iter_concept_files(root):
        payload = _payload_from_file(path)
        urn = str(payload["urn"])
        namespace, slug, version = parse_urn(urn)
        if version is None:
            raise ValueError(
                f"Concept file {path} URN {urn!r} must include an explicit version segment"
            )
        existing = (
            await session.execute(select(Axiom).where(Axiom.urn == urn))
        ).scalar_one_or_none()
        if existing is None:
            session.add(
                Axiom(
                    id=str(uuid.uuid4()),
                    urn=urn,
                    namespace=namespace,
                    slug=slug,
                    version=version,
                    content=payload,
                )
            )
            inserted += 1
        else:
            await session.execute(
                update(Axiom)
                .where(Axiom.urn == urn)
                .values(
                    namespace=namespace,
                    slug=slug,
                    version=version,
                    content=payload,
                )
            )
            updated += 1
    await session.flush()
    return inserted, updated


__all__ = ["seed_axioms"]
