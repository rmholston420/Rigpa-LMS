"""Group K acceptance checks (Slice 1.K1).

Verifies the spec's explicit acceptance criteria for the plugin Protocol
contract and the Forge rename:

* ``from rigpa.core.plugins import RigpaPlugin`` succeeds and the four
  optional sub-protocols are importable.
* No live module under ``rigpa/`` or ``docs/`` contains the literal token
  ``tektos`` (case-insensitive), excluding ADR amendment text.
* ``backend/src/rigpa/plugins/base.py`` no longer exists.
"""

from __future__ import annotations

import importlib
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.phase1


REPO_ROOT = Path(__file__).resolve().parents[3]


def test_rigpa_plugin_protocol_importable() -> None:
    mod = importlib.import_module("rigpa.core.plugins")
    for name in (
        "RigpaPlugin",
        "HasRouter",
        "HasMCPServer",
        "HasMigrations",
        "HasEventHandlers",
    ):
        assert hasattr(mod, name), f"rigpa.core.plugins missing export: {name}"


def test_plugins_base_abc_removed() -> None:
    legacy = REPO_ROOT / "backend" / "src" / "rigpa" / "plugins" / "base.py"
    assert not legacy.exists(), f"Legacy ABC still present at {legacy}"


def test_no_tektos_references_outside_adr() -> None:
    """ADR-039: lint rule must pass — zero live ``tektos`` mentions."""
    src_root = REPO_ROOT / "backend" / "src" / "rigpa"
    docs_root = REPO_ROOT / "docs"
    pattern = re.compile(r"tektos", re.IGNORECASE)

    hits: list[str] = []
    for root in (src_root, docs_root):
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix not in {".py", ".md"}:
                continue
            # ADR amendment text is excluded by the lint rule.
            if "/adr/" in path.as_posix():
                continue
            try:
                content = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            if pattern.search(content):
                hits.append(path.relative_to(REPO_ROOT).as_posix())

    assert hits == [], f"Unexpected tektos references: {hits}"


def test_forge_agent_roster_exists() -> None:
    roster = REPO_ROOT / "docs" / "FORGE_AGENT_ROSTER.md"
    assert roster.exists(), "docs/FORGE_AGENT_ROSTER.md must exist per ADR-039"
    content = roster.read_text(encoding="utf-8")
    assert "Forge Agent Roster" in content
    assert "ADR-039" in content
