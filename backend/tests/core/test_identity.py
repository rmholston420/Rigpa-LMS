"""Tests for ``rigpa.core.identity`` (Group G — Slice 1.G1).

The :class:`IdentityConfig` schema mirrors the committed S5 Constitutional
Layer at repo root. These tests use a minimal valid manifest (just the
sections the kernel hard-depends on); the real file carries more sections
that flow through via ``extra="allow"``.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from rigpa.core.identity import (
    IDENTITY_FILENAME,
    IdentityConfig,
    find_identity_path,
    load_identity_config,
)

pytestmark = pytest.mark.phase1


VALID_TOML = """
[identity]
name = "R.M. Holston"
role = "Tibetan Buddhist Lama"

[[vows]]
id = "ahimsa"
tradition = "pratimoksha"
statement = "Cause no harm."

[non_negotiables]
rules = ["NR-001: Provenance preserved.", "NR-002: Single-user."]

[governance]
default_change_tier = "HUMAN_REVIEW"

[schema]
version = "0.1.0"
"""


# ---------------------------------------------------------------------------
# load_identity_config — happy path
# ---------------------------------------------------------------------------


def test_load_returns_typed_config(tmp_path: Path) -> None:
    (tmp_path / IDENTITY_FILENAME).write_text(VALID_TOML)
    cfg = load_identity_config(tmp_path)

    assert isinstance(cfg, IdentityConfig)
    assert cfg.identity.name == "R.M. Holston"
    assert cfg.identity.role == "Tibetan Buddhist Lama"
    assert len(cfg.vows) == 1
    assert cfg.vows[0].id == "ahimsa"
    assert cfg.vows[0].tradition == "pratimoksha"
    assert len(cfg.non_negotiables.rules) == 2
    assert cfg.governance.default_change_tier == "HUMAN_REVIEW"
    assert cfg.schema_.version == "0.1.0"


def test_extra_editorial_sections_pass_through(tmp_path: Path) -> None:
    """``extra="allow"`` means extra top-level tables are carried, not rejected."""
    toml = VALID_TOML + '\n[tone]\nstyle = "direct"\n[practice]\nminimum_minutes_per_day = 20\n'
    (tmp_path / IDENTITY_FILENAME).write_text(toml)
    cfg = load_identity_config(tmp_path)
    # Pydantic stores extras alongside named fields when extra="allow"
    dumped = cfg.model_dump(by_alias=True)
    assert "tone" in dumped
    assert dumped["tone"]["style"] == "direct"


def test_repo_root_identity_loads() -> None:
    """The committed IDENTITY.toml at repo root must validate."""
    cfg = load_identity_config()
    # Every kernel-required field present and typed
    assert cfg.identity.name
    assert cfg.identity.role
    assert cfg.vows
    assert cfg.non_negotiables.rules
    assert cfg.governance.default_change_tier
    assert cfg.schema_.version


# ---------------------------------------------------------------------------
# load_identity_config — failure modes
# ---------------------------------------------------------------------------


def test_missing_file_raises_filenotfound(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="IDENTITY.toml"):
        load_identity_config(tmp_path)


def test_missing_file_message_mentions_adr_041(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="ADR-041"):
        load_identity_config(tmp_path)


def test_missing_required_section_rejected(tmp_path: Path) -> None:
    # Drop the [governance] block — kernel hard-requires it
    toml = VALID_TOML.replace('\n[governance]\ndefault_change_tier = "HUMAN_REVIEW"\n', "\n")
    (tmp_path / IDENTITY_FILENAME).write_text(toml)
    with pytest.raises(ValidationError, match="governance"):
        load_identity_config(tmp_path)


def test_missing_identity_role_rejected(tmp_path: Path) -> None:
    toml = VALID_TOML.replace('role = "Tibetan Buddhist Lama"\n', "")
    (tmp_path / IDENTITY_FILENAME).write_text(toml)
    with pytest.raises(ValidationError, match="role"):
        load_identity_config(tmp_path)


def test_empty_vows_rejected(tmp_path: Path) -> None:
    """At least one vow is required."""
    toml = """
[identity]
name = "X"
role = "Y"

[non_negotiables]
rules = ["one rule"]

[governance]
default_change_tier = "HUMAN_REVIEW"

[schema]
version = "0.1.0"
"""
    (tmp_path / IDENTITY_FILENAME).write_text(toml)
    with pytest.raises(ValidationError, match="vows"):
        load_identity_config(tmp_path)


def test_empty_non_negotiable_rules_rejected(tmp_path: Path) -> None:
    toml = VALID_TOML.replace(
        'rules = ["NR-001: Provenance preserved.", "NR-002: Single-user."]',
        "rules = []",
    )
    (tmp_path / IDENTITY_FILENAME).write_text(toml)
    with pytest.raises(ValidationError, match="rules"):
        load_identity_config(tmp_path)


def test_vow_missing_tradition_rejected(tmp_path: Path) -> None:
    toml = VALID_TOML.replace('tradition = "pratimoksha"\n', "")
    (tmp_path / IDENTITY_FILENAME).write_text(toml)
    with pytest.raises(ValidationError, match="tradition"):
        load_identity_config(tmp_path)


# ---------------------------------------------------------------------------
# find_identity_path — upward walk
# ---------------------------------------------------------------------------


def test_find_walks_upward_to_parent(tmp_path: Path) -> None:
    (tmp_path / IDENTITY_FILENAME).write_text(VALID_TOML)
    nested = tmp_path / "a" / "b" / "c"
    nested.mkdir(parents=True)

    found = find_identity_path(nested)
    assert found is not None
    assert found.resolve() == (tmp_path / IDENTITY_FILENAME).resolve()


def test_find_returns_none_or_outside_when_absent(tmp_path: Path) -> None:
    """When tmp_path has no IDENTITY.toml, find_identity_path either returns
    None or walks past tmp_path to the repo's own IDENTITY.toml; both are
    correct behaviour for the upward-walk strategy."""
    nested = tmp_path / "x" / "y"
    nested.mkdir(parents=True)
    found = find_identity_path(nested)
    if found is not None:
        assert tmp_path not in found.parents


def test_explicit_root_does_not_walk_upward(tmp_path: Path) -> None:
    (tmp_path / IDENTITY_FILENAME).write_text(VALID_TOML)
    nested = tmp_path / "deep"
    nested.mkdir()
    with pytest.raises(FileNotFoundError):
        load_identity_config(nested)


def test_default_load_succeeds_from_cwd() -> None:
    """Default (root=None) cwd-based lookup finds the committed file."""
    cfg = load_identity_config()
    # Smoke: every required field present
    assert cfg.identity.name
    assert cfg.non_negotiables.rules
    assert cfg.governance.default_change_tier
