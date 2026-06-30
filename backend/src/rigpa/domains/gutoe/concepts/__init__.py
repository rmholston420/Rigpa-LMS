"""GUTOE concepts: URN parser + YAML resolver (ADR-015).

GUTOE concepts (axioms, principles, definitions) are stored as YAML files
under namespaces like ``ethics/``, ``epistemics/``, ``practice/`` and addressed
by URN. The canonical URN form is::

    urn:gutoe:<namespace>:<slug>.v<n>

where ``<namespace>`` is one or more dot-separated segments (``ethics`` or
``ethics.nonharm``), ``<slug>`` is a kebab-cased identifier within that
namespace, and ``.v<n>`` is an optional version. When omitted, the latest
on-disk version wins.

The on-disk layout mirrors the namespace, so
``urn:gutoe:ethics:nonharm.v1`` resolves to
``concepts/ethics/nonharm.v1.yaml``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

_URN_PATTERN = re.compile(
    r"^urn:gutoe:(?P<namespace>[a-z][a-z0-9.]*):"
    r"(?P<slug>[a-z0-9][a-z0-9-]*)"
    r"(?:\.v(?P<version>\d+))?$"
)
_CONCEPTS_ROOT = Path(__file__).parent


class URNError(ValueError):
    """Raised when a string is not a valid GUTOE URN."""


def parse_urn(urn: str) -> tuple[str, str, int | None]:
    """Parse a GUTOE URN into ``(namespace, slug, version | None)``.

    Args:
        urn: GUTOE URN string, e.g. ``urn:gutoe:ethics:nonharm.v1``.

    Returns:
        Tuple of ``(namespace, slug, version)``. ``version`` is ``None`` when
        the URN omits a version segment.

    Raises:
        URNError: If *urn* does not match the canonical GUTOE URN grammar.
    """
    match = _URN_PATTERN.match(urn)
    if not match:
        raise URNError(f"Invalid GUTOE URN: {urn!r}")
    namespace = match.group("namespace")
    slug = match.group("slug")
    version_str = match.group("version")
    version = int(version_str) if version_str else None
    return namespace, slug, version


def resolve_urn(urn: str, root: Path | None = None) -> dict[str, Any]:
    """Resolve a GUTOE URN to the parsed YAML content for that concept.

    Args:
        urn: GUTOE URN to resolve.
        root: Optional override for the concepts root directory. Defaults to
            the package directory containing this module.

    Returns:
        Parsed YAML body as a dict.

    Raises:
        URNError: If *urn* is not a valid GUTOE URN.
        FileNotFoundError: If no concept YAML file exists for *urn*.
    """
    namespace, slug, version = parse_urn(urn)
    concepts_root = root if root is not None else _CONCEPTS_ROOT
    ns_path = concepts_root / namespace.replace(".", "/")
    if version is not None:
        path = ns_path / f"{slug}.v{version}.yaml"
        if not path.exists():
            raise FileNotFoundError(f"No concept file at {path} for {urn!r}")
    else:
        candidates = sorted(ns_path.glob(f"{slug}.v*.yaml"))
        if not candidates:
            raise FileNotFoundError(f"No concept files found for {urn!r}")
        path = candidates[-1]
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(
            f"Concept file {path} did not parse to a YAML mapping; got {type(loaded).__name__}"
        )
    return loaded


def iter_concept_files(root: Path | None = None) -> list[Path]:
    """Return every ``*.v*.yaml`` concept file under the concepts root.

    Args:
        root: Optional override for the concepts root directory.

    Returns:
        Sorted list of absolute paths to concept YAML files.
    """
    concepts_root = root if root is not None else _CONCEPTS_ROOT
    return sorted(concepts_root.rglob("*.v*.yaml"))


__all__ = [
    "URNError",
    "iter_concept_files",
    "parse_urn",
    "resolve_urn",
]
