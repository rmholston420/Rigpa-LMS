"""rigpa.core.identity — IDENTITY.toml loader + Pydantic schema (ADR-041).

The kernel REFUSES to start if ``IDENTITY.toml`` is missing or fails schema
validation. This module exposes:

* :class:`IdentityConfig` — Pydantic v2 root model describing the committed
  ``IDENTITY.toml`` structure (the S5 Constitutional Layer authored by the
  user). The schema is deliberately permissive — most sections accept
  ``extra="allow"`` — so editorial additions to the manifest never break
  kernel boot. The fields the kernel HARD-DEPENDS on (identity name/role,
  the non-negotiables list, schema version, governance default tier) are
  required and typed.
* :func:`load_identity_config` — read + validate ``IDENTITY.toml`` from the
  repo root, raising :class:`FileNotFoundError` (missing) or
  :class:`pydantic.ValidationError` (malformed).

Resolution strategy
-------------------
The loader walks **upward** from the supplied ``root`` (or current working
directory) looking for ``IDENTITY.toml``. This makes the kernel boot succeed
whether the process was started from ``./``, ``./backend/``, or any nested
sub-directory under the repo (which is how ``uvicorn`` is typically launched
during development).

If a caller passes an explicit ``root=Path(...)``, only that directory is
checked (no upward walk) — useful for tests pointing at a temp directory.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "IDENTITY_FILENAME",
    "IdentityConfig",
    "find_identity_path",
    "load_identity_config",
]

IDENTITY_FILENAME = "IDENTITY.toml"


# ---------------------------------------------------------------------------
# Section schemas. Each accepts ``extra="allow"`` so the manifest can carry
# editorial / documentation fields beyond what the kernel reads at boot. The
# fields below are the ones the kernel itself hard-depends on; the rest are
# carried through transparently for plugins and the constitution renderer.
# ---------------------------------------------------------------------------


class _IdentitySection(BaseModel):
    """``[identity]`` — who the kernel believes it is serving."""

    model_config = ConfigDict(extra="allow")

    name: str
    role: str


class _Vow(BaseModel):
    """A single ``[[vows]]`` table entry (Pratimoksha / Bodhisattva / Samaya / epistemic)."""

    model_config = ConfigDict(extra="allow")

    id: str
    tradition: str
    statement: str


class _NonNegotiablesSection(BaseModel):
    """``[non_negotiables]`` — the rules surfaced verbatim in every agent prompt."""

    model_config = ConfigDict(extra="allow")

    rules: list[str] = Field(min_length=1)


class _GovernanceSection(BaseModel):
    """``[governance]`` — pointers into the signed constitution and ChangeApprovalProtocol defaults."""

    model_config = ConfigDict(extra="allow")

    default_change_tier: str


class _SchemaSection(BaseModel):
    """``[schema]`` — file-format version. Kernel hard-fails on unknown major."""

    model_config = ConfigDict(extra="allow")

    version: str


class IdentityConfig(BaseModel):
    """Schema for ``IDENTITY.toml`` (ADR-041).

    Mirrors the committed S5 Constitutional Layer structure. The five sections
    declared below are required; any others (``tone``, ``practice``,
    ``contemplative``, ``resources``, ``agent_defaults``, …) flow through via
    ``extra="allow"`` so the manifest can be extended without code changes.
    """

    model_config = ConfigDict(extra="allow")

    identity: _IdentitySection
    vows: list[_Vow] = Field(min_length=1)
    non_negotiables: _NonNegotiablesSection
    governance: _GovernanceSection
    schema_: _SchemaSection = Field(alias="schema")


def find_identity_path(start: Path | None = None) -> Path | None:
    """Walk upward from ``start`` (default: cwd) looking for ``IDENTITY.toml``.

    Returns the resolved :class:`Path` to the first match found, or ``None`` if
    no ``IDENTITY.toml`` exists in ``start`` or any of its ancestors.
    """
    cursor = (start or Path.cwd()).resolve()
    seen_root = False
    while not seen_root:
        candidate = cursor / IDENTITY_FILENAME
        if candidate.is_file():
            return candidate
        if cursor.parent == cursor:
            seen_root = True
        else:
            cursor = cursor.parent
    return None


def load_identity_config(root: Path | None = None) -> IdentityConfig:
    """Load and validate ``IDENTITY.toml``.

    Behaviour:

    * ``root=None`` (default) — walk upward from cwd looking for
      ``IDENTITY.toml`` (the production path; tolerates being launched from
      ``./backend/`` or any nested directory).
    * ``root=Path(...)`` — only check ``root / "IDENTITY.toml"``. No upward
      walk. Useful for tests pointing at a temp directory.

    Raises
    ------
    FileNotFoundError
        If ``IDENTITY.toml`` cannot be located. Message instructs the user
        to ``cp IDENTITY.toml.example IDENTITY.toml`` (per spec).
    pydantic.ValidationError
        If the file exists but does not satisfy :class:`IdentityConfig`.
    """
    if root is None:
        path = find_identity_path()
        if path is None:
            raise FileNotFoundError(
                f"{IDENTITY_FILENAME} not found in cwd or any parent. "
                "This file is required for kernel boot (ADR-041). "
                "Run: cp IDENTITY.toml.example IDENTITY.toml and edit."
            )
    else:
        path = root / IDENTITY_FILENAME
        if not path.is_file():
            raise FileNotFoundError(
                f"{IDENTITY_FILENAME} not found at {path}. "
                "This file is required for kernel boot (ADR-041). "
                "Run: cp IDENTITY.toml.example IDENTITY.toml and edit."
            )

    with path.open("rb") as f:
        data = tomllib.load(f)
    return IdentityConfig.model_validate(data)
