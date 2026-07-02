"""Slice 2B — DELIVER collaborator wiring + Qdrant-degraded safety.

These tests cover the two Slice 2B seams that live in
``rigpa_gnosis.pipeline.graph``:

* ``build_pipeline_dependencies`` places ``session`` / ``knowsys_writeback``
  / ``qdrant_upserter`` on the returned :class:`PipelineDependencies`, and
  ``build_graph`` binds them into the DELIVER node (proven by running a graph
  whose DELIVER shim records the kwargs it received).
* The defensive Qdrant construction leaves ``qdrant_upserter=None`` (and does
  NOT raise) when the ``AsyncQdrantClient`` cannot be built — a research run
  must never hard-fail at startup because of Qdrant.
"""

from __future__ import annotations

import sys
import types
import uuid
from typing import Any

import pytest
from rigpa_gnosis.pipeline import graph as graph_mod
from rigpa_gnosis.pipeline.graph import (
    build_graph,
    build_pipeline_dependencies,
)
from rigpa_gnosis.pipeline.state import GnosisState
from rigpa_gnosis.settings import GnosisSettings


def _mk_state() -> GnosisState:
    return GnosisState(thread_id=uuid.uuid4().hex, raw_query="wire the deliver node")


def test_build_pipeline_dependencies_puts_collaborators_on_bundle() -> None:
    session = object()
    knowsys_writeback = object()
    qdrant_upserter = object()

    deps = build_pipeline_dependencies(
        settings=GnosisSettings(),
        session=session,
        knowsys_writeback=knowsys_writeback,
        qdrant_upserter=qdrant_upserter,
        publish_events=False,
    )

    assert deps.session is session
    assert deps.knowsys_writeback is knowsys_writeback
    assert deps.qdrant_upserter is qdrant_upserter


@pytest.mark.asyncio
async def test_build_graph_binds_collaborators_into_deliver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = object()
    knowsys_writeback = object()
    qdrant_upserter = object()

    captured: dict[str, Any] = {}

    async def _fake_scope(state: GnosisState, **_: Any) -> dict[str, Any]:
        return {"current_stage": "SCOPE"}

    async def _fake_pass(state: GnosisState, **_: Any) -> dict[str, Any]:
        return {}

    async def _fake_deliver(state: GnosisState, **kwargs: Any) -> dict[str, Any]:
        captured.update(kwargs)
        return {"current_stage": "DELIVER"}

    monkeypatch.setattr(graph_mod, "run_scope", _fake_scope)
    monkeypatch.setattr(graph_mod, "run_search", _fake_pass)
    monkeypatch.setattr(graph_mod, "run_synthesize", _fake_pass)
    monkeypatch.setattr(graph_mod, "run_validate", _fake_pass)
    monkeypatch.setattr(graph_mod, "run_critique", _fake_pass)
    monkeypatch.setattr(graph_mod, "run_deliver", _fake_deliver)

    deps = build_pipeline_dependencies(
        settings=GnosisSettings(),
        session=session,
        knowsys_writeback=knowsys_writeback,
        qdrant_upserter=qdrant_upserter,
        publish_events=False,
    )
    compiled = build_graph(deps)
    await compiled.ainvoke(_mk_state())

    assert captured["session"] is session
    assert captured["knowsys_client"] is knowsys_writeback
    assert captured["qdrant_upserter"] is qdrant_upserter


def test_qdrant_construction_failure_degrades_to_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A broken ``AsyncQdrantClient`` leaves ``qdrant_upserter=None``, no raise."""
    fake_mod = types.ModuleType("qdrant_client")

    def _boom(*_: Any, **__: Any) -> Any:
        raise RuntimeError("qdrant unavailable")

    fake_mod.AsyncQdrantClient = _boom  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "qdrant_client", fake_mod)

    deps = build_pipeline_dependencies(
        settings=GnosisSettings(),
        publish_events=False,
    )

    assert deps.qdrant_upserter is None


def test_qdrant_construction_happy_path_wires_upserter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A working ``AsyncQdrantClient`` yields a live upserter from settings."""
    fake_mod = types.ModuleType("qdrant_client")

    class _FakeClient:
        def __init__(self, *_: Any, **__: Any) -> None:
            pass

    fake_mod.AsyncQdrantClient = _FakeClient  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "qdrant_client", fake_mod)

    deps = build_pipeline_dependencies(
        settings=GnosisSettings(),
        publish_events=False,
    )

    assert deps.qdrant_upserter is not None
    assert deps.qdrant_upserter.collection_name == "rigpa_gnosis"
