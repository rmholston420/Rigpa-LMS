"""Tests for ``rigpa.protocols.provenance`` (Slice 4.5).

Two contract-level assertions:

1. :class:`ProvenanceRecord` is importable from
   :mod:`rigpa.protocols.provenance` and *not* from ``rigpa_gnosis``.
   Phase-6 Forge relies on this import path — if we ever move the
   canonical definition back into the plugin, downstream imports
   break at kernel-load time.
2. :func:`license_detect` returns the expected SPDX identifier for
   well-known headers and ``None`` for unknown snippets.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from rigpa.protocols.provenance import ProvenanceRecord, license_detect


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


class TestLicenseDetect:
    def test_apache_2_header(self) -> None:
        snippet = "Apache License, Version 2.0, January 2004\nhttp://www.apache.org/licenses/"
        assert license_detect("https://github.com/foo/bar/LICENSE", snippet) == "Apache-2.0"

    def test_apache_2_spdx(self) -> None:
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
