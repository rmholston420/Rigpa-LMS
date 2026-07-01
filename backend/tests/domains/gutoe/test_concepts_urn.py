"""Tests for ``rigpa.domains.gutoe.concepts`` URN parser + resolver (Group H — Slice 1.H2)."""

from __future__ import annotations

from pathlib import Path

import pytest

from rigpa.domains.gutoe.concepts import (
    URNError,
    iter_concept_files,
    parse_urn,
    resolve_urn,
)

pytestmark = pytest.mark.phase1


# ── parse_urn ────────────────────────────────────────────────────────────


def test_parse_urn_with_explicit_version() -> None:
    ns, slug, version = parse_urn("urn:gutoe:ethics:nonharm.v1")
    assert ns == "ethics"
    assert slug == "nonharm"
    assert version == 1


def test_parse_urn_with_nested_namespace() -> None:
    ns, slug, version = parse_urn("urn:gutoe:practice.advanced:protected-state.v2")
    assert ns == "practice.advanced"
    assert slug == "protected-state"
    assert version == 2


def test_parse_urn_without_version_returns_none() -> None:
    ns, slug, version = parse_urn("urn:gutoe:ethics:nonharm")
    assert ns == "ethics"
    assert slug == "nonharm"
    assert version is None


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "not-a-urn",
        "urn:gutoe:",
        "urn:gutoe:ethics",
        "urn:gutoe:ethics:Nonharm.v1",  # uppercase slug
        "urn:gutoe:Ethics:nonharm.v1",  # uppercase namespace
        "urn:other:ethics:nonharm.v1",
        "urn:gutoe:ethics:nonharm.v",  # missing version number
        "urn:gutoe:ethics:nonharm.va",  # non-digit version
        "urn:gutoe:ethics:nonharm.v1 ",  # trailing whitespace
    ],
)
def test_parse_urn_rejects_malformed(bad: str) -> None:
    with pytest.raises(URNError):
        parse_urn(bad)


# ── resolve_urn against committed starter axioms ─────────────────────────


def test_resolve_urn_returns_dict_for_committed_axiom() -> None:
    payload = resolve_urn("urn:gutoe:ethics:nonharm.v1")
    assert isinstance(payload, dict)
    assert payload["urn"] == "urn:gutoe:ethics:nonharm.v1"
    assert payload["title"] == "Non-harm principle"
    assert payload["version"] == 1


def test_resolve_urn_picks_latest_when_version_omitted(tmp_path: Path) -> None:
    ns_dir = tmp_path / "ethics"
    ns_dir.mkdir()
    (ns_dir / "demo.v1.yaml").write_text(
        "urn: urn:gutoe:ethics:demo.v1\ntitle: v1\nversion: 1\n",
        encoding="utf-8",
    )
    (ns_dir / "demo.v3.yaml").write_text(
        "urn: urn:gutoe:ethics:demo.v3\ntitle: v3\nversion: 3\n",
        encoding="utf-8",
    )
    (ns_dir / "demo.v2.yaml").write_text(
        "urn: urn:gutoe:ethics:demo.v2\ntitle: v2\nversion: 2\n",
        encoding="utf-8",
    )
    payload = resolve_urn("urn:gutoe:ethics:demo", root=tmp_path)
    assert payload["version"] == 3


def test_resolve_urn_missing_file_raises() -> None:
    with pytest.raises(FileNotFoundError):
        resolve_urn("urn:gutoe:ethics:does-not-exist.v1")


def test_resolve_urn_missing_namespace_raises() -> None:
    with pytest.raises(FileNotFoundError):
        resolve_urn("urn:gutoe:nosuchns:foo.v1")


def test_resolve_urn_invalid_raises_urn_error() -> None:
    with pytest.raises(URNError):
        resolve_urn("garbage")


def test_resolve_urn_rejects_non_mapping_yaml(tmp_path: Path) -> None:
    ns_dir = tmp_path / "ethics"
    ns_dir.mkdir()
    (ns_dir / "scalar.v1.yaml").write_text("just-a-string\n", encoding="utf-8")
    with pytest.raises(ValueError):
        resolve_urn("urn:gutoe:ethics:scalar.v1", root=tmp_path)


# ── starter axiom set (the spec requires at least 10) ────────────────────


def test_starter_axiom_set_has_at_least_ten() -> None:
    files = iter_concept_files()
    assert len(files) >= 10, f"expected >=10 starter axioms, got {len(files)}"


def test_every_starter_axiom_resolves_and_is_well_formed() -> None:
    required_keys = {"urn", "title", "version", "domain", "content"}
    for path in iter_concept_files():
        # Files live as <root>/<ns>/<slug>.v<n>.yaml — derive URN from path.
        rel = path.relative_to(
            Path(__import__("rigpa.domains.gutoe.concepts", fromlist=["x"]).__file__).parent
        )
        ns = "/".join(rel.parts[:-1]).replace("/", ".")
        name = rel.name
        slug, _, rest = name.partition(".v")
        version_str = rest.removesuffix(".yaml")
        urn = f"urn:gutoe:{ns}:{slug}.v{version_str}"
        payload = resolve_urn(urn)
        missing = required_keys - set(payload.keys())
        assert not missing, f"{urn} is missing keys: {missing}"
        assert payload["urn"] == urn, f"on-disk urn mismatch for {path}"


def test_starter_axioms_cover_all_three_namespaces() -> None:
    files = iter_concept_files()
    namespaces = {path.parent.name for path in files}
    assert {"ethics", "epistemics", "practice"}.issubset(namespaces)
