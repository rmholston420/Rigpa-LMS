"""Unit tests for the SYNTHESIZE regex fallback (Slice 4.5)."""

from __future__ import annotations

from rigpa_gnosis.pipeline.prompts.citation import (
    extract_citation_indices,
    extract_claims_from_prose,
)


class TestExtractCitationIndices:
    def test_multiple_indices_preserved_in_order(self) -> None:
        assert extract_citation_indices("a [1] b [2] c [1]") == [1, 2, 1]

    def test_no_markers_returns_empty(self) -> None:
        assert extract_citation_indices("no markers here") == []

    def test_two_digit_index(self) -> None:
        assert extract_citation_indices("see [42] please") == [42]


class TestExtractClaimsFromProse:
    def test_two_sentences_two_claims(self) -> None:
        prose = "Rigpa is awareness [1]. Sems is ordinary mind [2]."
        pairs = extract_claims_from_prose(prose)
        assert len(pairs) == 2
        assert pairs[0] == ("Rigpa is awareness", 1)
        assert pairs[1] == ("Sems is ordinary mind", 2)

    def test_sentence_without_citation_dropped(self) -> None:
        prose = "First a fact [1]. Second is a hunch. Third cites again [2]."
        pairs = extract_claims_from_prose(prose)
        # "Second is a hunch." is dropped for lacking a citation marker.
        assert [c[1] for c in pairs] == [1, 2]

    def test_multiple_markers_uses_first_index(self) -> None:
        prose = "Combined claim [3][4]."
        pairs = extract_claims_from_prose(prose)
        assert pairs[0][1] == 3

    def test_empty_prose_returns_empty(self) -> None:
        assert extract_claims_from_prose("") == []
