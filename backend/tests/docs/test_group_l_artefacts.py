"""Group L acceptance — every mandatory documentation artefact exists.

This test backs the Phase 1 Definition-of-Done item: ``docs/SLOS.md,
docs/MODEL_ROUTING.md, docs/BLE_PROTOCOL.md, docs/FORGE_AGENT_ROSTER.md,
docs/SLICE_TEMPLATE.md, docs/CODING_STANDARD.md,
docs/CONTEMPLATIVE_STATE_ONTOLOGY.md, docs/CONSTITUTION_HARDWARE_KEYS.md,
docs/SECURITY.md all exist`` (paste.txt §8).

It also verifies the JSON schema artefacts produced by Group E + Group L
(``event_envelope.json``, ``intention.json``, ``goal.json``) are valid
JSON and that ``goal.json`` is the documented alias for ``intention.json``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.phase1


REPO_ROOT = Path(__file__).resolve().parents[3]
DOCS = REPO_ROOT / "docs"


MANDATORY_DOCS = (
    "SLOS.md",
    "MODEL_ROUTING.md",
    "BLE_PROTOCOL.md",
    "FORGE_AGENT_ROSTER.md",
    "SLICE_TEMPLATE.md",
    "CODING_STANDARD.md",
    "CONTEMPLATIVE_STATE_ONTOLOGY.md",
    "CONSTITUTION_HARDWARE_KEYS.md",
    "SECURITY.md",
)


MANDATORY_SCHEMAS = (
    "event_envelope.json",
    "intention.json",
    "goal.json",
)


@pytest.mark.parametrize("name", MANDATORY_DOCS)
def test_doc_exists_and_nonempty(name: str) -> None:
    path = DOCS / name
    assert path.exists(), f"Missing required doc: docs/{name}"
    content = path.read_text(encoding="utf-8")
    assert content.strip(), f"docs/{name} is empty"


@pytest.mark.parametrize("name", MANDATORY_SCHEMAS)
def test_schema_is_valid_json(name: str) -> None:
    path = DOCS / "schemas" / name
    assert path.exists(), f"Missing required schema: docs/schemas/{name}"
    json.loads(path.read_text(encoding="utf-8"))


def test_goal_schema_is_intention_alias() -> None:
    goal = json.loads((DOCS / "schemas" / "goal.json").read_text(encoding="utf-8"))
    assert "$ref" in goal, "goal.json must $ref intention.json (legacy alias)"
    assert "intention" in goal["$ref"], "goal.json must point at intention schema"


def test_session_handoff_present() -> None:
    """Phase 1 DoD: SESSION_HANDOFF.md must exist (rewritten end-of-session)."""
    candidates = [REPO_ROOT / "SESSION_HANDOFF.md", DOCS / "SESSION_HANDOFF.md"]
    assert any(c.exists() for c in candidates), "SESSION_HANDOFF.md must exist"
