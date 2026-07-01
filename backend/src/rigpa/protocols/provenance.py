"""Kernel-level ProvenanceRecord (Slice 4.5).

This module is the canonical location of the ``ProvenanceRecord``
schema. It lives in the kernel protocols layer — ``rigpa.protocols`` —
specifically so that downstream domain plugins (Forge in Phase 6,
Magi in Phase 5) can import it without depending on ``rigpa_gnosis``.
ADR-007 forbids direct cross-plugin imports; the kernel protocols
layer is the sanctioned shared vocabulary.

Slice 4.5 introduces the minimal viable shape:

* Every field the SYNTHESIZE stage populates is required or has a
  well-defined default.
* :func:`license_detect` is a pure-Python heuristic that inspects a
  content snippet for well-known SPDX-detectable headers. It does
  **not** perform network I/O in Slice 4.5 — the ``requests.head``
  Content-Type check described in the spec is deferred to Slice 4.J
  (ProvenanceRecord hardening) so the SYNTHESIZE stage stays
  fully offline-testable.

Trust tiers follow the Integration Plan §20.4 convention:

* ``1`` — first-party (``rmholston420``-owned repos, IDENTITY.toml
  authored source material).
* ``2`` — peer-reviewed / authoritative (arXiv, Nature, government
  reference sites).
* ``3`` — open-web (default for anything not proven higher).
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "ProvenanceRecord",
    "license_detect",
]


class ProvenanceRecord(BaseModel):
    """Provenance metadata attached to every synthesized Claim.

    Attributes:
        source_url: Canonical URL the claim was sourced from. Non-web
            sources use scheme-prefixed pseudo-URLs (``knowsys://…``,
            ``memory://…``) to keep the field non-null.
        retrieval_timestamp: UTC wall-clock time the underlying
            :class:`~rigpa_gnosis.pipeline.schemas.SearchResult` was
            captured. Copied verbatim by the SYNTHESIZE node.
        embedding_model_id: The model identifier used to embed the
            claim text (e.g. ``"BAAI/bge-base-en-v1.5"``).
        confidence: 0.0–1.0 scalar. SYNTHESIZE sets this from the
            underlying ``SearchResult.relevance_score`` clipped into
            ``[0.0, 1.0]``.
        trust_tier: Integer trust tier (1 / 2 / 3) — see module docstring.
        license: SPDX identifier when detectable, otherwise ``None``.
            Populated by :func:`license_detect` at synthesis time.
        commit_sha: Populated for first-party sources whose provenance
            was resolved to a git commit; ``None`` for web sources.
    """

    model_config = ConfigDict(extra="forbid")

    source_url: str = Field(min_length=1, max_length=2048)
    retrieval_timestamp: datetime
    embedding_model_id: str = Field(min_length=1, max_length=128)
    confidence: float = Field(ge=0.0, le=1.0)
    trust_tier: int = Field(ge=1, le=3)
    license: str | None = Field(default=None, max_length=64)
    commit_sha: str | None = Field(default=None, max_length=64)


# ---------------------------------------------------------------------------
# License detection heuristic
# ---------------------------------------------------------------------------

# Ordered from most specific to least specific — the first regex that
# matches wins. Keep patterns short; the goal is high-precision, not
# exhaustive coverage. Full-text license detection is a Slice 4.J
# concern.
_LICENSE_PATTERNS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    ("Apache-2.0", re.compile(r"Apache\s+License[,\s]+Version\s+2\.0", re.IGNORECASE)),
    ("Apache-2.0", re.compile(r"SPDX-License-Identifier:\s*Apache-2\.0", re.IGNORECASE)),
    ("MIT", re.compile(r"\bMIT\s+License\b", re.IGNORECASE)),
    ("MIT", re.compile(r"SPDX-License-Identifier:\s*MIT\b", re.IGNORECASE)),
    ("BSD-3-Clause", re.compile(r"BSD\s+3-Clause", re.IGNORECASE)),
    ("BSD-3-Clause", re.compile(r"SPDX-License-Identifier:\s*BSD-3-Clause", re.IGNORECASE)),
    ("GPL-3.0", re.compile(r"GNU\s+GENERAL\s+PUBLIC\s+LICENSE[\s\S]{0,120}Version\s+3", re.IGNORECASE)),
    ("GPL-3.0", re.compile(r"SPDX-License-Identifier:\s*GPL-3\.0", re.IGNORECASE)),
)


def license_detect(url: str, content_snippet: str) -> str | None:
    """Return an SPDX license identifier if detectable, else ``None``.

    Slice 4.5 implements the pure-Python content-inspection path:
    scans ``content_snippet`` for well-known license header patterns.
    ``url`` is accepted for API compatibility with the Slice 4.J
    hardening pass, which will add URL-pattern short-circuits (e.g.
    ``github.com/*/LICENSE`` → check the returned Content-Type).

    Args:
        url: The source URL. Accepted for future short-circuit logic;
            unused in Slice 4.5 to keep the helper deterministic and
            offline-safe.
        content_snippet: The retrieved text to scan. Typically the
            first ~6 kB of a ``LICENSE`` / ``COPYING`` file, but any
            snippet is acceptable.

    Returns:
        An SPDX identifier (``"Apache-2.0"``, ``"MIT"``,
        ``"BSD-3-Clause"``, ``"GPL-3.0"``) or ``None`` when no known
        pattern matches. Never raises.
    """
    del url  # Slice-4.J will use this for github.com/*/LICENSE HEAD check
    if not content_snippet:
        return None
    for spdx, pattern in _LICENSE_PATTERNS:
        if pattern.search(content_snippet):
            return spdx
    return None


# ---------------------------------------------------------------------------
# Convenience constructors (used by SYNTHESIZE tests)
# ---------------------------------------------------------------------------


def _utc_now() -> datetime:
    """Return timezone-aware UTC now — exposed for test monkeypatching."""
    return datetime.now(timezone.utc)
