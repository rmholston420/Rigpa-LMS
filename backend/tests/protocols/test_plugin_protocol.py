"""Tests for the RigpaPlugin Protocol contract (ADR-001, ADR-009).

Verifies:
- The six required fields are enforced by ``isinstance(obj, RigpaPlugin)``.
- Each optional ``Has*`` Protocol is independently checkable.
- ``topological_sort`` orders plugins respecting the ``requires`` graph.
- ``topological_sort`` raises :class:`CycleDetectedError` on cycles.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import APIRouter

from rigpa.core.plugins import (
    CycleDetectedError,
    HasEventHandlers,
    HasMCPServer,
    HasMigrations,
    HasRouter,
    RigpaPlugin,
    topological_sort,
)

# ---------------------------------------------------------------------------
# Stub plugin builders
# ---------------------------------------------------------------------------


def _make_plugin(
    name: str,
    *,
    requires: tuple[str, ...] = (),
    provides: tuple[str, ...] = (),
    version: str = "1.0.0",
    kernel_compat: str = ">=0.1",
):
    """Return a fresh class instance that satisfies the RigpaPlugin Protocol."""

    class _P:
        pass

    inst = _P()
    inst.name = name
    inst.version = version
    inst.requires = requires
    inst.provides = provides
    inst.kernel_compat = kernel_compat

    async def startup(app):  # noqa: D401, ANN001
        return None

    async def shutdown():  # noqa: D401
        return None

    async def health_check():  # noqa: D401
        return {"status": "ok"}

    inst.startup = startup  # type: ignore[attr-defined]
    inst.shutdown = shutdown  # type: ignore[attr-defined]
    inst.health_check = health_check  # type: ignore[attr-defined]
    return inst


# ---------------------------------------------------------------------------
# Required Protocol — field absence rejects isinstance
# ---------------------------------------------------------------------------


@pytest.mark.phase1
class TestRequiredProtocol:
    def test_complete_plugin_satisfies_protocol(self):
        plugin = _make_plugin("complete")
        assert isinstance(plugin, RigpaPlugin)

    @pytest.mark.parametrize(
        "missing_field",
        ["name", "version", "requires", "provides", "kernel_compat"],
    )
    def test_missing_field_fails_isinstance(self, missing_field: str):
        plugin = _make_plugin("p")
        delattr(plugin, missing_field)
        assert not isinstance(plugin, RigpaPlugin)

    @pytest.mark.parametrize("missing_method", ["startup", "shutdown", "health_check"])
    def test_missing_method_fails_isinstance(self, missing_method: str):
        plugin = _make_plugin("p")
        delattr(plugin, missing_method)
        assert not isinstance(plugin, RigpaPlugin)


# ---------------------------------------------------------------------------
# Optional Has* Protocols are independently checkable
# ---------------------------------------------------------------------------


@pytest.mark.phase1
class TestOptionalProtocols:
    def test_has_router_positive_and_negative(self):
        class WithRouter:
            def get_router(self) -> APIRouter:
                return APIRouter()

        class WithoutRouter:
            pass

        assert isinstance(WithRouter(), HasRouter)
        assert not isinstance(WithoutRouter(), HasRouter)

    def test_has_mcp_server_positive_and_negative(self):
        class WithMCP:
            def get_mcp_server(self) -> object:
                return object()

        class WithoutMCP:
            pass

        assert isinstance(WithMCP(), HasMCPServer)
        assert not isinstance(WithoutMCP(), HasMCPServer)

    def test_has_migrations_positive_and_negative(self):
        class WithMig:
            migrations_path: Path = Path("/tmp/migs")

        class WithoutMig:
            pass

        assert isinstance(WithMig(), HasMigrations)
        assert not isinstance(WithoutMig(), HasMigrations)

    def test_has_event_handlers_positive_and_negative(self):
        class WithHandlers:
            def get_event_handlers(self) -> dict[str, object]:
                return {}

        class WithoutHandlers:
            pass

        assert isinstance(WithHandlers(), HasEventHandlers)
        assert not isinstance(WithoutHandlers(), HasEventHandlers)

    def test_optional_protocols_are_orthogonal(self):
        """A plugin can satisfy any subset of optional Protocols independently."""

        class RouterOnly:
            def get_router(self) -> APIRouter:
                return APIRouter()

        inst = RouterOnly()
        assert isinstance(inst, HasRouter)
        assert not isinstance(inst, HasMCPServer)
        assert not isinstance(inst, HasMigrations)
        assert not isinstance(inst, HasEventHandlers)


# ---------------------------------------------------------------------------
# Topological sort
# ---------------------------------------------------------------------------


@pytest.mark.phase1
class TestTopologicalSort:
    def test_empty_input(self):
        assert topological_sort([]) == []

    def test_single_plugin(self):
        a = _make_plugin("a")
        assert topological_sort([a]) == [a]

    def test_orders_dependency_before_dependant(self):
        a = _make_plugin("a")
        b = _make_plugin("b", requires=("a",))
        ordered = topological_sort([b, a])
        names = [p.name for p in ordered]
        assert names.index("a") < names.index("b")

    def test_chain_of_three(self):
        a = _make_plugin("a")
        b = _make_plugin("b", requires=("a",))
        c = _make_plugin("c", requires=("b",))
        ordered = topological_sort([c, a, b])
        names = [p.name for p in ordered]
        assert names == ["a", "b", "c"]

    def test_diamond_dependency(self):
        a = _make_plugin("a")
        b = _make_plugin("b", requires=("a",))
        c = _make_plugin("c", requires=("a",))
        d = _make_plugin("d", requires=("b", "c"))
        ordered = topological_sort([d, c, b, a])
        names = [p.name for p in ordered]
        assert names[0] == "a"
        assert names[-1] == "d"
        assert names.index("b") < names.index("d")
        assert names.index("c") < names.index("d")

    def test_missing_dependency_is_treated_as_satisfied(self):
        """Plugins listing requirements absent from the batch still sort cleanly."""
        a = _make_plugin("a", requires=("does_not_exist",))
        ordered = topological_sort([a])
        assert ordered == [a]

    def test_simple_cycle_raises(self):
        a = _make_plugin("a", requires=("b",))
        b = _make_plugin("b", requires=("a",))
        with pytest.raises(CycleDetectedError):
            topological_sort([a, b])

    def test_self_loop_raises(self):
        a = _make_plugin("a", requires=("a",))
        with pytest.raises(CycleDetectedError):
            topological_sort([a])

    def test_three_node_cycle_raises(self):
        a = _make_plugin("a", requires=("c",))
        b = _make_plugin("b", requires=("a",))
        c = _make_plugin("c", requires=("b",))
        with pytest.raises(CycleDetectedError):
            topological_sort([a, b, c])
