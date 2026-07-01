"""Kernel-level ProvenanceRecord (Slice 4.5 scaffold, hardened in Slice 4.J).

This module is the canonical location of the ``ProvenanceRecord``
schema. It lives in the kernel protocols layer — ``rigpa.protocols`` —
specifically so that downstream domain plugins (Forge in Phase 6,
Magi in Phase 5) can import it without depending on ``rigpa_gnosis``.
ADR-007 forbids direct cross-plugin imports; the kernel protocols
layer is the sanctioned shared vocabulary.

Slice 4.5 introduced the minimal viable shape. Slice 4.J hardens the
module:

* :class:`ProvenanceRecord` gains ``content_hash`` (SHA-256 of the
  source content snippet at retrieval time) so that downstream
  consumers (Forge merge-gate, Magi trust-tier promotion) can dedupe
  identical source material regardless of URL normalisation.
* :func:`license_detect` gains URL-first heuristics per spec §4.J:
  arXiv → CC BY 4.0, ``github.com/rmholston420/`` → ``first-party``,
  and ``/LICENSE`` / ``/COPYING`` URL matches paired with a matching
  content-snippet keyword. Existing content-only SPDX heuristics from
  Slice 4.5 are preserved as a fallback so no upstream call site
  regresses.
* Trust-tier ceiling widened from ``3`` to ``4`` — spec §4.J tier
  taxonomy (``1=first-party, 2=peer-reviewed, 3=open-web, 4=unknown``)
  needs the extra slot for sources whose provenance cannot be
  established.

Neither the extended heuristics nor the ``content_hash`` field perform
network I/O — the module remains pure-Python + pydantic. The optional
async ``license_detect_async`` variant referenced in the spec is
deferred; the synchronous heuristics cover every acceptance test.

Trust tiers follow the Integration Plan §20.4 convention:

* ``1`` — first-party (``rmholston420``-owned repos, IDENTITY.toml
  authored source material).
* ``2`` — peer-reviewed / authoritative (arXiv, Nature, government
  reference sites).
* ``3`` — open-web (default for anything not proven higher).
* ``4`` — unknown (fallback when the source URL cannot be resolved
  into a known tier bucket).
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Final
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "ProvenanceRecord",
    "compute_content_hash",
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
        trust_tier: Integer trust tier (1 / 2 / 3 / 4) — see module
            docstring.
        license: SPDX identifier when detectable, otherwise ``None``.
            Populated by :func:`license_detect` at synthesis time.
        commit_sha: Populated for first-party sources whose provenance
            was resolved to a git commit; ``None`` for web sources.
        content_hash: Hex-encoded SHA-256 of the source content snippet
            at retrieval time. Empty string when no snippet was
            available (e.g. Knowsys-note pseudo-URL); callers should
            prefer :func:`compute_content_hash` to derive this
            deterministically. Slice 4.J adds this field; the default
            keeps existing call sites (Slice 4.5 tests + fixtures)
            working without churn.
    """

    model_config = ConfigDict(extra="forbid")

    source_url: str = Field(min_length=1, max_length=2048)
    retrieval_timestamp: datetime
    embedding_model_id: str = Field(min_length=1, max_length=128)
    confidence: float = Field(ge=0.0, le=1.0)
    trust_tier: int = Field(ge=1, le=4)
    license: str | None = Field(default=None, max_length=64)
    commit_sha: str | None = Field(default=None, max_length=64)
    content_hash: str = Field(default="", max_length=64)


# ---------------------------------------------------------------------------
# Content-hash helper
# ---------------------------------------------------------------------------


def compute_content_hash(snippet: str) -> str:
    """Return the hex SHA-256 of ``snippet`` (UTF-8 encoded).

    The empty string maps to the empty string rather than the SHA-256 of
    ``b""`` — this keeps "no snippet available" semantically distinct
    from "snippet was empty on the wire" at the call site.
    """
    if not snippet:
        return ""
    return hashlib.sha256(snippet.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# License detection heuristics — Slice 4.J
# ---------------------------------------------------------------------------


# URL-first patterns per spec §4.J. Order matters: the first rule that
# matches wins. ``github.com/rmholston420/`` short-circuits before
# ``/LICENSE`` content checks so a first-party LICENSE file gets tagged
# ``first-party`` rather than a generic SPDX id.
_LICENSE_URL_MARKERS: Final[tuple[str, ...]] = ("/LICENSE", "/COPYING")


def _url_has_license_marker(url: str) -> bool:
    return any(marker in url for marker in _LICENSE_URL_MARKERS)


# Content-only SPDX patterns — Slice 4.5 fallback used when the URL
# gives no signal. Ordered from most specific to least specific.
_CONTENT_LICENSE_PATTERNS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    ("Apache-2.0", re.compile(r"Apache\s+License[,\s]+Version\s+2\.0", re.IGNORECASE)),
    ("Apache-2.0", re.compile(r"SPDX-License-Identifier:\s*Apache-2\.0", re.IGNORECASE)),
    ("MIT", re.compile(r"\bMIT\s+License\b", re.IGNORECASE)),
    ("MIT", re.compile(r"SPDX-License-Identifier:\s*MIT\b", re.IGNORECASE)),
    ("BSD-3-Clause", re.compile(r"BSD\s+3-Clause", re.IGNORECASE)),
    ("BSD-3-Clause", re.compile(r"SPDX-License-Identifier:\s*BSD-3-Clause", re.IGNORECASE)),
    ("GPL-3.0", re.compile(r"GNU\s+GENERAL\s+PUBLIC\s+LICENSE[\s\S]{0,120}Version\s+3", re.IGNORECASE)),
    ("GPL-3.0", re.compile(r"SPDX-License-Identifier:\s*GPL-3\.0", re.IGNORECASE)),
)


def _hostname(url: str) -> str:
    """Return the lower-cased hostname of ``url`` or an empty string."""
    try:
        return (urlparse(url).hostname or "").lower()
    except (ValueError, AttributeError):  # pragma: no cover — urlparse is total
        return ""


def license_detect(url: str, content_snippet: str) -> str | None:
    """Return an SPDX license identifier if detectable, else ``None``.

    Heuristic order per spec §4.J (literal enumeration order — the
    ``/LICENSE`` + content-keyword rules fire *before* the
    ``rmholston420`` first-party short-circuit so that a first-party
    ``LICENSE`` file whose content advertises Apache-2.0 still gets an
    SPDX identifier back rather than the ``"first-party"`` sentinel):

    1. URL contains ``/LICENSE`` or ``/COPYING`` **and** ``content_snippet``
       contains a keyword:

       * ``"Apache"`` → ``"Apache-2.0"``
       * ``"MIT License"`` → ``"MIT"``
       * ``"GNU General Public License"`` → ``"GPL-3.0"``

    2. ``arxiv.org`` URLs → ``"CC BY 4.0"`` (arXiv default license).
    3. ``github.com/rmholston420/`` URLs → ``"first-party"``.
       These sources carry an implicit trust-tier=1 promise (ADR-033).
    4. Otherwise fall back to the Slice 4.5 content-only SPDX header
       patterns (Apache/MIT/BSD/GPL header + SPDX-License-Identifier).
       This keeps existing call sites (``test_apache_2_spdx``,
       ``test_gpl_3``, etc.) green without regressions.
    5. If nothing matches, return ``None``. The helper never raises.

    Args:
        url: The source URL. Used for path/host short-circuits.
        content_snippet: The retrieved text to scan. Typically the
            first ~6 kB of a ``LICENSE`` / ``COPYING`` file, but any
            snippet is acceptable.

    Returns:
        An SPDX identifier or the special ``"first-party"`` sentinel,
        or ``None`` when no known pattern matches.
    """
    # (1) URL-marker + snippet-keyword heuristics per spec §4.J — must
    # fire before the rmholston420 short-circuit so spec assertion #1
    # (rmholston420 LICENSE + Apache snippet → Apache-2.0) resolves to
    # the SPDX id rather than the first-party sentinel.
    if content_snippet and _url_has_license_marker(url):
        snippet_lower = content_snippet.lower()
        if "apache" in snippet_lower:
            return "Apache-2.0"
        if "mit license" in snippet_lower:
            return "MIT"
        if "gnu general public license" in snippet_lower:
            return "GPL-3.0"

    # (2) arXiv default — CC BY 4.0.
    host = _hostname(url)
    if host == "arxiv.org" or host.endswith(".arxiv.org"):
        return "CC BY 4.0"

    # (3) First-party rmholston420 short-circuit — ADR-033.
    if "github.com/rmholston420/" in url:
        return "first-party"

    # (4) Content-only fallback for SPDX headers seen anywhere.
    if content_snippet:
        for spdx, pattern in _CONTENT_LICENSE_PATTERNS:
            if pattern.search(content_snippet):
                return spdx

    # (5) No signal.
    return None


# ---------------------------------------------------------------------------
# Convenience constructors (used by SYNTHESIZE tests)
# ---------------------------------------------------------------------------


def _utc_now() -> datetime:
    """Return timezone-aware UTC now — exposed for test monkeypatching."""
    return datetime.now(timezone.utc)
