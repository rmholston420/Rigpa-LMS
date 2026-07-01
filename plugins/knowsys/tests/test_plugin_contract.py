"""RigpaPlugin Protocol conformance tests for the Knowsys plugin.

Slice 2.1 asserts the scaffold-parity contract:

- Structural Protocol conformance (``isinstance(plugin, RigpaPlugin)``).
- Required attribute presence and types (``requires``, ``provides``,
  ``kernel_compat``).
- Knowsys-specific values: ``name="knowsys"``, ``requires=("apex",)``,
  ``provides=("notes", "vector_search")``, ``kernel_compat=">=0.5,<1.0"``.
- Lifecycle methods are async callables.
- ``health_check()`` returns in under 500 ms without touching I/O
  (Slice 2.1 acceptance budget).

Adds Knowsys-only invariants that grow with the plugin:

- ``test_no_direct_embedding_model_import`` — ADR-036 invariant:
  Knowsys never imports an embedding-model client directly. Gnosis is
  the single embedding authority; Knowsys accesses embeddings only
  through ``rigpa_knowsys.services.embedding_protocol.EmbeddingService``.
- ``test_no_cross_plugin_imports`` — ADR-007 spirit: Knowsys never
  imports any other plugin's package.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
import sys
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from rigpa.core.plugins import RigpaPlugin
from rigpa_knowsys.plugin import KnowsysPlugin

# ADR-036: gnosis is the sole embedding authority. Knowsys must never import
# any of these clients directly. The allow-listed indirection is
# ``rigpa_knowsys.services.embedding_protocol.EmbeddingService``.
FORBIDDEN_EMBEDDING_IMPORTS: tuple[str, ...] = (
    "fastembed",
    "sentence_transformers",
    "openai",
    "anthropic",
    "cohere",
    "voyageai",
    "mistralai",
    "google.generativeai",
)

# ADR-007 spirit: Knowsys must not depend on any sibling plugin.
FORBIDDEN_CROSS_PLUGIN_PACKAGES: tuple[str, ...] = (
    "rigpa_biolink",
    "rigpa_gnosis",
    "rigpa_magi",
    "rigpa_forge",
    "rigpa_vlife",
    "rigpa_neurolink",
    "rigpa_healthlink",
    "rigpa_apex",
    "rigpa_plugin_scaffold",
)

_SRC_ROOT = Path(__file__).resolve().parents[1] / "src" / "rigpa_knowsys"


def _iter_source_files() -> list[Path]:
    """Return every ``*.py`` under the Knowsys ``src/rigpa_knowsys`` tree."""
    return sorted(_SRC_ROOT.rglob("*.py"))


def _iter_import_names(source: str) -> list[str]:
    """Yield every dotted module name referenced by ``import`` / ``from`` nodes."""
    tree = ast.parse(source)
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            names.append(node.module)
    return names


# ---------------------------------------------------------------------------
# RigpaPlugin Protocol conformance (Slice 2.1 acceptance)
# ---------------------------------------------------------------------------


def test_plugin_satisfies_protocol(plugin: KnowsysPlugin) -> None:
    """``KnowsysPlugin`` structurally satisfies :class:`RigpaPlugin` (ADR-001)."""
    assert isinstance(plugin, RigpaPlugin)


def test_required_attributes_present(plugin: KnowsysPlugin) -> None:
    """All five required Protocol attributes exist with the right type."""
    assert isinstance(plugin.name, str) and plugin.name
    assert isinstance(plugin.version, str) and plugin.version
    assert isinstance(plugin.requires, tuple)
    assert all(isinstance(r, str) for r in plugin.requires)
    assert isinstance(plugin.provides, tuple)
    assert all(isinstance(p, str) for p in plugin.provides)
    assert isinstance(plugin.kernel_compat, str) and plugin.kernel_compat


def test_knowsys_declares_apex_dependency(plugin: KnowsysPlugin) -> None:
    """ADR-009 wiring: Knowsys consumes ``apex.intention.updated`` (Slice 2.12)."""
    assert plugin.name == "knowsys"
    assert plugin.requires == ("apex",)


def test_knowsys_provides_notes_and_vector_search(plugin: KnowsysPlugin) -> None:
    """Downstream plugins declare ``requires=('notes',)`` or ``('vector_search',)``."""
    assert plugin.provides == ("notes", "vector_search")


def test_knowsys_targets_v0_5_kernel(plugin: KnowsysPlugin) -> None:
    """Kernel API frozen at ``v0.1-phase-1``; Knowsys pins ``>=0.5,<1.0``."""
    assert plugin.kernel_compat == ">=0.5,<1.0"


def test_lifecycle_methods_are_async(plugin: KnowsysPlugin) -> None:
    """``startup``, ``shutdown`` and ``health_check`` are coroutine functions."""
    assert inspect.iscoroutinefunction(plugin.startup)
    assert inspect.iscoroutinefunction(plugin.shutdown)
    assert inspect.iscoroutinefunction(plugin.health_check)


@pytest.mark.asyncio
async def test_startup_shutdown_round_trip(plugin: KnowsysPlugin) -> None:
    """A startup → shutdown cycle transitions the health state predictably."""
    app = FastAPI()
    await plugin.startup(app)
    healthy = await plugin.health_check()
    assert healthy["status"] == "ok"
    await plugin.shutdown()
    degraded = await plugin.health_check()
    assert degraded["status"] == "degraded"


@pytest.mark.asyncio
async def test_health_check_under_500ms(plugin: KnowsysPlugin) -> None:
    """``health_check()`` must return within the Slice 2.1 budget of 500 ms."""
    app = FastAPI()
    await plugin.startup(app)
    start = time.perf_counter()
    result = await plugin.health_check()
    elapsed_ms = (time.perf_counter() - start) * 1000
    assert result["status"] == "ok"
    assert elapsed_ms < 500, f"health_check took {elapsed_ms:.1f} ms (budget 500 ms)"
    await plugin.shutdown()


def test_plugin_class_is_importable_from_package_root() -> None:
    """``from rigpa_knowsys import KnowsysPlugin`` must work (entry-point convention)."""
    from rigpa_knowsys import KnowsysPlugin as ReexportedPlugin

    assert ReexportedPlugin is KnowsysPlugin


def test_asyncio_can_run_lifecycle_without_fixture() -> None:
    """Sanity: the coroutine methods work with plain ``asyncio.run`` too."""
    plugin = KnowsysPlugin()

    async def _cycle() -> dict:
        await plugin.startup(FastAPI())
        result = await plugin.health_check()
        await plugin.shutdown()
        return result

    result = asyncio.run(_cycle())
    assert result["status"] == "ok"


# ---------------------------------------------------------------------------
# ADR-036 contract — Knowsys does NOT directly import embedding-model clients
# ---------------------------------------------------------------------------


def test_no_direct_embedding_model_import() -> None:
    """AST-walk contract test (Phase 2 spec §7, ADR-036).

    Gnosis is the single embedding authority. Knowsys accesses embeddings
    only through the ``EmbeddingService`` Protocol living at
    ``rigpa_knowsys.services.embedding_protocol``. Any direct import of a
    concrete embedding client from Knowsys code violates ADR-036.
    """
    violations: list[str] = []
    for src_file in _iter_source_files():
        imports = _iter_import_names(src_file.read_text(encoding="utf-8"))
        for imp in imports:
            root = imp.split(".", 1)[0]
            for forbidden in FORBIDDEN_EMBEDDING_IMPORTS:
                forbidden_root = forbidden.split(".", 1)[0]
                if root == forbidden_root:
                    violations.append(
                        f"{src_file.relative_to(_SRC_ROOT.parent.parent)}: imports {imp!r} "
                        f"(forbidden by ADR-036; use EmbeddingService instead)"
                    )
    assert not violations, "ADR-036 embedding-authority violations:\n" + "\n".join(violations)


# ---------------------------------------------------------------------------
# ADR-007 spirit — Knowsys does NOT import sibling plugins
# ---------------------------------------------------------------------------


def test_no_cross_plugin_imports() -> None:
    """AST-walk: Knowsys source must not import any sibling plugin package."""
    violations: list[str] = []
    for src_file in _iter_source_files():
        imports = _iter_import_names(src_file.read_text(encoding="utf-8"))
        for imp in imports:
            root = imp.split(".", 1)[0]
            if root in FORBIDDEN_CROSS_PLUGIN_PACKAGES:
                violations.append(
                    f"{src_file.relative_to(_SRC_ROOT.parent.parent)}: imports {imp!r} "
                    f"(forbidden by ADR-007 spirit)"
                )
    # Runtime sys.modules cross-check for any already-imported cross-plugin symbol.
    import rigpa_knowsys  # noqa: F401

    knowsys_modules = [name for name in sys.modules if name.startswith("rigpa_knowsys")]
    for mod_name in knowsys_modules:
        mod = sys.modules[mod_name]
        for attr in dir(mod):
            for prefix in FORBIDDEN_CROSS_PLUGIN_PACKAGES:
                if attr.startswith(prefix):
                    violations.append(
                        f"{mod_name} exposes {attr!r} (forbidden cross-plugin prefix {prefix!r})"
                    )
    assert not violations, "cross-plugin import violations:\n" + "\n".join(violations)


# ---------------------------------------------------------------------------
# ADR-007 letter — knowsys migrations never declare a cross-plugin FK
# (Phase 2 §7 line 757)
# ---------------------------------------------------------------------------


_KNOWSYS_OWNED_TABLES: frozenset[str] = frozenset(
    {
        "notes",
        "notes_embeddings",
        "notes_links",
        "notes_attachments",
        "notes_ingest_jobs",
        "notes_tags",
        "notes_tag_associations",
        "notes_review_cards",
        "notes_export_envelopes",
        "knowsys_saved_queries",  # SavedQuery (see models/query.py); knowsys-owned.
    }
)

_MIGRATIONS_ROOT = Path(__file__).resolve().parents[1] / "migrations" / "versions"


def _iter_migration_files() -> list[Path]:
    """Return every ``versions/*.py`` under the knowsys migrations tree."""
    if not _MIGRATIONS_ROOT.exists():
        return []
    return sorted(_MIGRATIONS_ROOT.glob("*.py"))


def _extract_foreignkey_targets(source: str) -> list[tuple[str, int]]:
    """Return ``(target_ref, lineno)`` for every ``ForeignKey('table.col')`` call.

    Only string-literal targets are decoded; dynamic targets (``ForeignKey(some_var)``)
    are ignored on the basis that the migration DSL always uses literal names.
    """
    tree = ast.parse(source)
    targets: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = None
        if isinstance(func, ast.Name):
            name = func.id
        elif isinstance(func, ast.Attribute):
            name = func.attr
        if name != "ForeignKey":
            continue
        if not node.args:
            continue
        first = node.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            targets.append((first.value, node.lineno))
    return targets


def test_no_cross_plugin_fk() -> None:
    """AST-walk migrations/versions/*.py: every ``ForeignKey`` targets an owned table.

    Encodes the Phase 2 §7 line 757 acceptance: knowsys migrations may only
    declare ``ForeignKey('<owned_table>.<col>')`` where ``<owned_table>`` is
    one of the knowsys-owned tables listed above. Any reference to a table
    from another plugin (or the kernel ``users`` table) violates ADR-007.
    """
    violations: list[str] = []
    for mig_file in _iter_migration_files():
        for target, lineno in _extract_foreignkey_targets(mig_file.read_text(encoding="utf-8")):
            table = target.split(".", 1)[0]
            if table not in _KNOWSYS_OWNED_TABLES:
                violations.append(
                    f"{mig_file.name}:{lineno} ForeignKey({target!r}) "
                    f"references non-knowsys table {table!r} (ADR-007 violation)"
                )
    assert not violations, "cross-plugin FK violations in knowsys migrations:\n" + "\n".join(
        violations
    )
