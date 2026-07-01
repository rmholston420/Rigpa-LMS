"""Tests for ``rigpa.protocols.provenance`` (Slice 4.5 scaffold, Slice 4.J hardening).

Contract-level assertions from Slice 4.5 (import path stability, extra
field rejection, content-only SPDX heuristics) are preserved verbatim so
the hardening in Slice 4.J does not regress any upstream caller.

Slice 4.J adds the following spec-mandated assertions (spec §4.J):

1. ``license_detect("https://github.com/rmholston420/Rigpa-v3/blob/main/LICENSE",
   "Apache License")`` returns ``"Apache-2.0"``.
2. ``license_detect("https://arxiv.org/abs/2506.05690", "")`` returns
   ``"CC BY 4.0"``.
3. ``license_detect("https://unknown.example.com/page", "")`` returns
   ``None``.
4. ``ProvenanceRecord`` validates with ``confidence=0.97``, ``trust_tier=2``.

Plus supplementary coverage for the new ``content_hash`` field and the
``first-party`` short-circuit specific to ``github.com/rmholston420/``
URLs (ADR-033).
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from rigpa.protocols.provenance import (
    ProvenanceRecord,
    compute_content_hash,
    license_detect,
)


class TestProvenanceRecordImport:
    def test_importable_from_kernel_protocols(self) -> None:
        # Any downstream plugin (Forge, Magi) must be able to do this
        # without depending on rigpa_gnosis.
        from rigpa.protocols.provenance import ProvenanceRecord as PR  # noqa: N814

        assert PR is ProvenanceRecord

    def test_not_re_exported_from_gnosis_plugin(self) -> None:
        # Sanity: the plugin __init__ should NOT shadow the kernel
        # export; the plugin is a consumer, not a re-publisher.
        import rigpa_gnosis  # noqa: PLC0415 — deliberate late import

        assert not hasattr(rigpa_gnosis, "ProvenanceRecord")

    def test_construction_minimum_shape(self) -> None:
        rec = ProvenanceRecord(
            source_url="https://example.com/x",
            retrieval_timestamp=datetime.now(timezone.utc),
            embedding_model_id="BAAI/bge-base-en-v1.5",
            confidence=0.87,
            trust_tier=3,
        )
        assert rec.license is None
        assert rec.commit_sha is None
        assert rec.trust_tier == 3
        # Slice 4.J: content_hash defaults to the empty string so
        # pre-4.J call sites continue to construct records without
        # churn.
        assert rec.content_hash == ""

    def test_extra_forbid(self) -> None:
        with pytest.raises(Exception):  # noqa: B017 — pydantic ValidationError
            ProvenanceRecord(
                source_url="u",
                retrieval_timestamp=datetime.now(timezone.utc),
                embedding_model_id="m",
                confidence=0.5,
                trust_tier=1,
                bogus_field="nope",  # type: ignore[call-arg]
            )

    # Slice 4.J spec §4.J assertion #4
    def test_validates_with_confidence_097_trust_tier_2(self) -> None:
        rec = ProvenanceRecord(
            source_url="https://arxiv.org/abs/2506.05690",
            retrieval_timestamp=datetime.now(timezone.utc),
            embedding_model_id="BAAI/bge-base-en-v1.5",
            confidence=0.97,
            trust_tier=2,
        )
        assert rec.confidence == pytest.approx(0.97)
        assert rec.trust_tier == 2

    def test_trust_tier_4_unknown_is_valid(self) -> None:
        """Slice 4.J widens the trust-tier ceiling to accommodate tier 4."""
        rec = ProvenanceRecord(
            source_url="knowsys://note/abc",
            retrieval_timestamp=datetime.now(timezone.utc),
            embedding_model_id="BAAI/bge-base-en-v1.5",
            confidence=0.5,
            trust_tier=4,
        )
        assert rec.trust_tier == 4

    def test_trust_tier_out_of_range_rejected(self) -> None:
        with pytest.raises(Exception):  # noqa: B017 — pydantic ValidationError
            ProvenanceRecord(
                source_url="u",
                retrieval_timestamp=datetime.now(timezone.utc),
                embedding_model_id="m",
                confidence=0.5,
                trust_tier=5,
            )

    def test_content_hash_roundtrips(self) -> None:
        rec = ProvenanceRecord(
            source_url="https://example.com/x",
            retrieval_timestamp=datetime.now(timezone.utc),
            embedding_model_id="m",
            confidence=0.5,
            trust_tier=3,
            content_hash="a" * 64,
        )
        assert rec.content_hash == "a" * 64


class TestLicenseDetect:
    # --- Slice 4.5 content-only fallback path (preserved) -----------------

    def test_apache_2_header(self) -> None:
        snippet = "Apache License, Version 2.0, January 2004\nhttp://www.apache.org/licenses/"
        assert license_detect("https://github.com/foo/bar/LICENSE", snippet) == "Apache-2.0"

    def test_apache_2_spdx(self) -> None:
        # No /LICENSE marker in URL — falls through to content-only path.
        snippet = "SPDX-License-Identifier: Apache-2.0\n\ncode goes here"
        assert license_detect("https://example.com/file.py", snippet) == "Apache-2.0"

    def test_mit_header(self) -> None:
        snippet = "The MIT License (MIT)\n\nCopyright (c) 2020 Somebody"
        assert license_detect("https://example.com/LICENSE", snippet) == "MIT"

    def test_bsd_3_clause(self) -> None:
        snippet = "BSD 3-Clause License\n\nRedistribution and use in source..."
        assert license_detect("https://example.com/L", snippet) == "BSD-3-Clause"

    def test_gpl_3(self) -> None:
        snippet = "GNU GENERAL PUBLIC LICENSE\n" + " " * 10 + "Version 3, 29 June 2007"
        assert license_detect("https://example.com/COPYING", snippet) == "GPL-3.0"

    def test_no_match_returns_none(self) -> None:
        assert license_detect("https://example.com/", "just some random prose") is None

    def test_empty_snippet_returns_none(self) -> None:
        assert license_detect("https://example.com/", "") is None

    # --- Slice 4.J spec §4.J.verification assertions ---------------------

    def test_spec_assertion_1_apache_license_on_rmholston420(self) -> None:
        # Spec §4.J.verification assertion #1: rmholston420 LICENSE URL
        # + "Apache License" snippet resolves to "Apache-2.0". The
        # /LICENSE + snippet rule fires before the rmholston420 short-
        # circuit precisely so this assertion holds (see module docstring).
        assert (
            license_detect(
                "https://github.com/rmholston420/Rigpa-v3/blob/main/LICENSE",
                "Apache License",
            )
            == "Apache-2.0"
        )

    def test_apache_license_on_non_first_party_github(self) -> None:
        # Same shape as the spec example but on a non-first-party fork:
        # the /LICENSE + snippet rule fires and returns "Apache-2.0".
        assert (
            license_detect(
                "https://github.com/upstream-owner/lib/blob/main/LICENSE",
                "Apache License",
            )
            == "Apache-2.0"
        )

    def test_spec_assertion_2_arxiv_default_cc_by(self) -> None:
        assert (
            license_detect("https://arxiv.org/abs/2506.05690", "")
            == "CC BY 4.0"
        )

    def test_arxiv_subdomain_also_matches(self) -> None:
        assert (
            license_detect("https://export.arxiv.org/abs/2506.05690", "")
            == "CC BY 4.0"
        )

    def test_spec_assertion_3_unknown_url_returns_none(self) -> None:
        assert license_detect("https://unknown.example.com/page", "") is None

    def test_first_party_short_circuit(self) -> None:
        """Slice 4.J: ``github.com/rmholston420/`` → ``first-party`` (ADR-033)."""
        assert (
            license_detect(
                "https://github.com/rmholston420/anything/blob/main/README.md",
                "",
            )
            == "first-party"
        )

    def test_license_marker_with_mit_keyword(self) -> None:
        assert (
            license_detect(
                "https://github.com/x/y/LICENSE",
                "MIT License terms",
            )
            == "MIT"
        )

    def test_license_marker_with_gpl_keyword(self) -> None:
        assert (
            license_detect(
                "https://gnu.example.com/project/COPYING",
                "This is the GNU General Public License text",
            )
            == "GPL-3.0"
        )


class TestComputeContentHash:
    def test_empty_string_maps_to_empty(self) -> None:
        assert compute_content_hash("") == ""

    def test_hash_is_stable(self) -> None:
        a = compute_content_hash("hello world")
        b = compute_content_hash("hello world")
        assert a == b

    def test_hash_is_hex_64(self) -> None:
        h = compute_content_hash("payload")
        assert len(h) == 64
        assert all(c in "0123456789abcdef" for c in h)

    def test_hash_differs_for_different_content(self) -> None:
        assert compute_content_hash("a") != compute_content_hash("b")
