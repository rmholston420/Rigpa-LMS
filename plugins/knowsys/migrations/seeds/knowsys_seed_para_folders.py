"""CLI entry point for the Slice 2.10 PARA folder seed.

Usage::

    python plugins/knowsys/migrations/seeds/knowsys_seed_para_folders.py

Delegates to :func:`rigpa_knowsys.services.vault_init.seed_para_folders`,
which handles both the DB rows (``notes`` with ``type='folder'``) and the
matching filesystem directories under ``settings.vault_path``.

The script is idempotent (ADR-046): running it repeatedly on the same
database + vault directory converges to the same state, so it is safe to
invoke from ``make migrate`` or a container start-up hook.

Exit codes:
    0 — seed applied (or already applied; no-op on re-run).
    1 — unexpected error; traceback is written to stderr.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from typing import TYPE_CHECKING

from rigpa.core.database import AsyncSessionLocal
from rigpa_knowsys.db import register_models
from rigpa_knowsys.services.vault_init import PARA_FOLDERS, seed_para_folders
from rigpa_knowsys.settings import KnowsysSettings

if TYPE_CHECKING:
    from pathlib import Path

log = logging.getLogger("knowsys.seed.para_folders")


async def _run(vault_path: Path) -> int:
    """Run the seed against the configured session factory.

    Split out from :func:`main` so tests and library callers can drive the
    seed without going through ``sys.exit``.
    """
    # Ensure all Knowsys ORM classes are attached to ``Base.metadata`` before
    # any query is issued. Idempotent, so safe to call unconditionally.
    register_models()

    async with AsyncSessionLocal() as session:
        seeded = await seed_para_folders(session, vault_path)

    log.info(
        "PARA folder seed complete: %d folders under %s (%s)",
        len(seeded),
        vault_path,
        ", ".join(PARA_FOLDERS),
    )
    return 0


def main() -> int:
    """Command-line entry point."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    # Instantiating ``KnowsysSettings`` here (rather than at import time)
    # gives tests a clean seam to monkeypatch env vars before the script
    # reads them.
    settings = KnowsysSettings()
    try:
        return asyncio.run(_run(settings.vault_path))
    except Exception:  # noqa: BLE001 - CLI boundary: log + non-zero exit
        log.exception("PARA folder seed failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
