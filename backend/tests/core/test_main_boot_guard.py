"""Tests for the kernel identity boot guard (Group G — Slice 1.G1).

These are unit tests that exercise the boot guard logic *without* actually
spinning up the FastAPI lifespan (which would require DB / Redis / Neo4j
connectivity in this hermetic sandbox). The lifespan integration is verified
indirectly: the only Group-G boot-time change is the call to
``load_identity_config()`` immediately after ``configure_logging``, so we
verify that the function raises the right error class when the file is
missing and returns the expected typed config otherwise.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from rigpa.core.identity import IDENTITY_FILENAME, load_identity_config

pytestmark = pytest.mark.phase1


def test_boot_guard_raises_when_identity_missing(tmp_path: Path) -> None:
    # Empty tmp_path — no IDENTITY.toml at root
    with pytest.raises(FileNotFoundError) as excinfo:
        load_identity_config(tmp_path)

    msg = str(excinfo.value)
    assert IDENTITY_FILENAME in msg
    assert "ADR-041" in msg
    assert "IDENTITY.toml.example" in msg  # error message guides the operator


def test_boot_guard_succeeds_with_committed_identity() -> None:
    """The repo's IDENTITY.toml must satisfy the schema or production boot
    would fail on every deploy. This is the integration anchor."""
    cfg = load_identity_config()
    # Sanity checks against the committed S5 Constitutional Layer
    assert cfg.identity.name
    assert cfg.identity.role
    assert len(cfg.vows) >= 1
    assert len(cfg.non_negotiables.rules) >= 1
    assert cfg.governance.default_change_tier in {
        "AUTONOMOUS",
        "HUMAN_REVIEW",
        "HUMAN_REQUIRED",
    }


def test_main_module_imports_load_identity_config() -> None:
    """Regression guard: main.py must import load_identity_config so the
    boot guard cannot silently regress to a no-op."""
    import rigpa.main as main_module

    assert hasattr(
        main_module, "load_identity_config"
    ), "rigpa.main lost its load_identity_config import — boot guard regressed"
