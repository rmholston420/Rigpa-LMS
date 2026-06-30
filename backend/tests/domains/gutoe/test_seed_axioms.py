"""Tests for ``rigpa.domains.gutoe.seed_axioms`` (Group H — Slice 1.H2)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.domains.gutoe.models import Axiom
from rigpa.domains.gutoe.seed_axioms import seed_axioms

pytestmark = pytest.mark.phase1


def _write_axiom(root: Path, namespace: str, slug: str, version: int) -> Path:
    """Write a minimal well-formed concept YAML and return the path."""
    ns_dir = root / namespace
    ns_dir.mkdir(parents=True, exist_ok=True)
    path = ns_dir / f"{slug}.v{version}.yaml"
    path.write_text(
        f"urn: urn:gutoe:{namespace}:{slug}.v{version}\n"
        f"title: {slug.title()}\n"
        f"version: {version}\n"
        f"domain: {namespace}\n"
        f"content: stub for tests\n",
        encoding="utf-8",
    )
    return path


async def test_seed_axioms_inserts_all_rows(db_session: AsyncSession, tmp_path: Path) -> None:
    _write_axiom(tmp_path, "ethics", "alpha", 1)
    _write_axiom(tmp_path, "ethics", "beta", 1)
    _write_axiom(tmp_path, "epistemics", "gamma", 1)

    inserted, updated = await seed_axioms(db_session, root=tmp_path)
    assert inserted == 3
    assert updated == 0

    rows = (await db_session.execute(select(Axiom))).scalars().all()
    urns = {row.urn for row in rows}
    assert "urn:gutoe:ethics:alpha.v1" in urns
    assert "urn:gutoe:ethics:beta.v1" in urns
    assert "urn:gutoe:epistemics:gamma.v1" in urns


async def test_seed_axioms_is_idempotent(db_session: AsyncSession, tmp_path: Path) -> None:
    _write_axiom(tmp_path, "ethics", "alpha", 1)

    inserted_first, _ = await seed_axioms(db_session, root=tmp_path)
    assert inserted_first == 1

    inserted_second, updated_second = await seed_axioms(db_session, root=tmp_path)
    assert inserted_second == 0
    assert updated_second == 1

    rows = (await db_session.execute(select(Axiom))).scalars().all()
    assert len(rows) == 1


async def test_seed_axioms_updates_existing_content(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    path = _write_axiom(tmp_path, "ethics", "alpha", 1)
    await seed_axioms(db_session, root=tmp_path)

    # Rewrite the file with an extended body, same URN.
    path.write_text(
        "urn: urn:gutoe:ethics:alpha.v1\n"
        "title: Alpha\n"
        "version: 1\n"
        "domain: ethics\n"
        "content: revised\n"
        "extra_key: present\n",
        encoding="utf-8",
    )
    await seed_axioms(db_session, root=tmp_path)

    row = (
        await db_session.execute(select(Axiom).where(Axiom.urn == "urn:gutoe:ethics:alpha.v1"))
    ).scalar_one()
    assert row.content["content"] == "revised"
    assert row.content.get("extra_key") == "present"


async def test_seed_axioms_rejects_unversioned_urn(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    ns = tmp_path / "ethics"
    ns.mkdir(parents=True)
    # File on disk has a version segment in its name, but the URN inside
    # the payload omits ``.vN`` — this must be rejected by the seeder.
    (ns / "broken.v1.yaml").write_text(
        "urn: urn:gutoe:ethics:broken\n"
        "title: Broken\n"
        "version: 1\n"
        "domain: ethics\n"
        "content: x\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="version"):
        await seed_axioms(db_session, root=tmp_path)


async def test_seed_axioms_rejects_missing_urn_key(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    ns = tmp_path / "ethics"
    ns.mkdir(parents=True)
    (ns / "broken.v1.yaml").write_text(
        "title: Broken\nversion: 1\ndomain: ethics\ncontent: x\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="urn"):
        await seed_axioms(db_session, root=tmp_path)


async def test_seed_committed_starter_axioms_succeeds(
    db_session: AsyncSession,
) -> None:
    inserted, updated = await seed_axioms(db_session)
    assert inserted + updated >= 10
    rows = (await db_session.execute(select(Axiom))).scalars().all()
    assert len(rows) >= 10
    namespaces = {row.namespace for row in rows}
    assert {"ethics", "epistemics", "practice"}.issubset(namespaces)
