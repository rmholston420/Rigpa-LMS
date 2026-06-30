"""Phase 1 Group B contract tests for :mod:`rigpa.core.vectors`.

Live pgvector behaviour (upsert/search/delete against a real Postgres with the
``vector`` extension) is covered by the Group C integration tests under
``backend/tests/integration/``. These tests focus on the Protocol shape, the
identifier validator, and the import surface \u2014 all runnable without a DB.
"""

from __future__ import annotations

import pytest

from rigpa.core.vectors import PgVectorStore, VectorStore
from rigpa.core.vectors.pgvector import _validate_identifier


@pytest.mark.phase1
class TestVectorStoreProtocol:
    """ADR-036: :class:`VectorStore` is a runtime-checkable Protocol."""

    def test_pgvector_satisfies_protocol(self) -> None:
        """The default pgvector adapter satisfies :class:`VectorStore`."""

        class _FakeEngine:
            pass

        store = PgVectorStore(engine=_FakeEngine())  # type: ignore[arg-type]
        assert isinstance(store, VectorStore)

    def test_class_missing_method_fails_isinstance(self) -> None:
        """A class missing a required method must NOT satisfy the Protocol."""

        class Incomplete:
            async def upsert(self, *a: object, **kw: object) -> None: ...
            async def search(self, *a: object, **kw: object) -> list[dict[str, object]]:
                return []

            # Missing: delete, is_healthy

        assert not isinstance(Incomplete(), VectorStore)


@pytest.mark.phase1
class TestIdentifierValidator:
    """Collection names interpolate into DDL; the validator must defang SQLi."""

    @pytest.mark.parametrize(
        "name",
        ["knowsys_vectors", "neurolink_eeg", "Axioms", "_internal", "A1_b2_c3"],
    )
    def test_accepts_valid_names(self, name: str) -> None:
        assert _validate_identifier(name) == name

    @pytest.mark.parametrize(
        "name",
        [
            "",
            "1leading_digit",
            "has space",
            "has-dash",
            "drop;table",
            "x" * 64,  # 64 chars: over the limit
            "naïve",  # non-ASCII letter
            "ends'with'quote",
        ],
    )
    def test_rejects_invalid_names(self, name: str) -> None:
        with pytest.raises(ValueError):
            _validate_identifier(name)


@pytest.mark.phase1
def test_public_api_surface() -> None:
    """``from rigpa.core.vectors import ...`` exposes the documented symbols."""
    import rigpa.core.vectors as vectors

    assert set(vectors.__all__) == {"PgVectorStore", "VectorStore"}
    assert hasattr(vectors, "PgVectorStore")
    assert hasattr(vectors, "VectorStore")
