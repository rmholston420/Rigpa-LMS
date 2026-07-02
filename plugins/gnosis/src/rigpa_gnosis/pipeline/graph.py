"""Gnosis research pipeline — LangGraph ``StateGraph`` runner (Slice 4.8).

Wires the six pipeline stages (SCOPE → SEARCH → SYNTHESIZE → VALIDATE →
CRITIQUE → DELIVER) into a linear ``StateGraph[GnosisState]``. The graph
is intentionally linear: fan-out lives *inside* SEARCH (PLAN sub-node)
and fan-out inside CRITIQUE stays off the main graph as per spec §4.G.
Per-stage collaborators (LOGOS, EmbeddingService, DB session, search
arms) are injected at build time via :class:`PipelineDependencies` so
individual tests can substitute mocks without monkey-patching the graph.

Design decisions
----------------

**Why LangGraph and not a bespoke async pipeline?**
Spec §16.1 fixed LangGraph as the runner for the Gnosis pipeline. This
slice honours that decision. The alternative (a hand-rolled async chain)
would re-implement checkpointing, resume, and node introspection that
LangGraph already provides.

**Why a linear graph if some stages are conditionally skipped?**
None of the six stages are actually skipped in the Slice 4.8 model —
CRITIQUE always runs (even when it produces zero notes), and DELIVER
always emits at least a stub result. Conditional edges (e.g. gate-fail
→ escalation branch) are out of scope for this slice; spec §4.G already
handles gate failure inside the CRITIQUE node by publishing a
``gnosis.confidence.delta`` event and leaving the state delta empty of
``stage_complete``. Slice 4.9 will add a DELIVER escalation branch when
``failure_mode`` is populated.

**Why the ``stage_`` prefix on node names?**
LangGraph 0.2+ forbids node names that collide with any key in the
state schema (``StateGraph.add_node`` raises ``ValueError: 'x' is
already being used as a state key``). ``GnosisState`` has ``scope``,
``synthesis``, ``validation``, and ``critique`` keys, so we prefix every
node with ``stage_``. The prefix is stable — external tracing and
checkpoint inspectors should key off ``STAGE_NODE_NAMES`` verbatim.

**Why bind collaborators via ``functools.partial``?**
LangGraph nodes must be ``(state: GnosisState) -> dict`` callables.
Every ``run_*`` shim keeps collaborators as keyword-only args so unit
tests can inject fakes. Binding via ``partial`` at build time keeps the
call site (``graph.ainvoke``) unaware of node internals and preserves
the shim signature for direct calls.

**Why ``MemorySaver`` as the default checkpointer?**
Per new setting ``GnosisSettings.checkpoint_db_path`` (Slice 4.8): when
unset (default), the pipeline runs in-memory — appropriate for tests,
single-invocation runs, and dev boxes where crash-resume isn't needed.
When set to a filesystem path, the graph uses ``AsyncSqliteSaver`` so a
failed run can resume from the last completed stage. The switch is
opaque to node code: both savers implement the ``BaseCheckpointSaver``
protocol.

Slice boundaries
----------------

Slice 4.8 ships:

* ``PipelineDependencies`` dataclass — the collaborator bundle nodes need.
* ``build_graph(deps, *, checkpointer=None)`` — compiled ``StateGraph``.
* ``make_checkpointer(path)`` — factory returning either a ``MemorySaver``
  (path=None) or a persisted ``AsyncSqliteSaver`` (path set).
* Public re-exports so ``rigpa_gnosis.service`` (Slice 4.9) can compose
  the runner without importing node modules directly.

Slice 4.9 will:

* Replace ``run_deliver`` stub with the full ``ResearchReport``
  assembly + Knowsys writeback + ``gnosis.embedding.ready`` event.
* Add persistence to ``research_threads`` at DELIVER (repays D22, D25).

Slice 4.M will:

* Add conditional edges for gate-failure escalation.
"""

from __future__ import annotations

import functools
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from rigpa_gnosis.pipeline.nodes.argue import run_argue
from rigpa_gnosis.pipeline.nodes.critique import run_critique
from rigpa_gnosis.pipeline.nodes.deliver import run_deliver
from rigpa_gnosis.pipeline.nodes.scope import run_scope
from rigpa_gnosis.pipeline.nodes.search import run_search
from rigpa_gnosis.pipeline.nodes.synthesize import run_synthesize
from rigpa_gnosis.pipeline.nodes.validate import run_validate
from rigpa_gnosis.pipeline.state import GnosisState

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from langgraph.checkpoint.base import BaseCheckpointSaver
    from sqlalchemy.ext.asyncio import AsyncSession

    from rigpa_gnosis.services.local_embedding import LocalEmbeddingService

__all__ = [
    "PipelineDependencies",
    "build_graph",
    "build_pipeline_dependencies",
    "make_checkpointer",
    "STAGE_NODE_NAMES",
]

log = logging.getLogger(__name__)


# --- Constants --------------------------------------------------------------

#: Canonical node names as they appear in the compiled ``StateGraph``.
#: External code (tests, checkpoint inspectors, tracing) may key on
#: these strings so we freeze them here.
#:
#: NOTE: LangGraph 0.2+ forbids node names that collide with any state
#: key. ``GnosisState`` has ``scope`` / ``synthesis`` / ``validation`` /
#: ``critique`` keys, so we prefix every node with ``stage_``. The
#: prefix is intentional and stable — checkpoint inspectors and
#: tracing dashboards should match on this exact vocabulary.
STAGE_NODE_NAMES: tuple[str, ...] = (
    "stage_scope",
    "stage_search",
    "stage_synthesize",
    "stage_validate",
    "stage_critique",
    "stage_deliver",
    "stage_argue",
)


# --- Collaborator bundle ----------------------------------------------------


class _LOGOSLike(Protocol):
    """Structural type for LOGOS-like collaborators.

    Kept as a duck-typed ``Protocol`` here (rather than importing
    ``LOGOSQueryService`` directly) so tests can supply stub objects
    without touching the kernel protocols module.
    """

    async def query_axiom(self, key: str) -> str: ...


class _SearchArmLike(Protocol):
    """Structural type for a single SEARCH arm callable.

    The concrete signature lives in ``pipeline.nodes.search``; this
    stand-in keeps ``PipelineDependencies`` importable without the
    (heavier) search arms module.
    """

    async def __call__(self, *args: Any, **kwargs: Any) -> Any: ...


@dataclass(frozen=True)
class PipelineDependencies:
    """Injected collaborators the pipeline nodes consume.

    All fields default to ``None`` so the graph can be built with a
    partial dependency bundle in tests. Nodes are responsible for
    surfacing a clear error when a required collaborator is missing —
    the graph builder does not validate presence.

    Attributes
    ----------
    logos:
        LOGOS query service used by SCOPE and CRITIQUE for constitutional
        axiom lookups.
    embedding_service:
        Embedding service used by SYNTHESIZE (claim embeddings) and
        VALIDATE (evidence embeddings + cosine gate).
    session:
        SQLAlchemy async session for stage-boundary persistence (SCOPE,
        SEARCH). Slice 4.9 adds DELIVER persistence.
    open_web_arm / knowsys_arm / memory_arm:
        The three SEARCH sub-arms. Missing arms cause SEARCH to fall
        back to the stub behaviour tracked in D20.
    scope_constraints:
        Free-text constraints appended to the SCOPE system prompt.
    """

    logos: _LOGOSLike | None = None
    embedding_service: LocalEmbeddingService | None = None
    session: AsyncSession | None = None
    open_web_arm: _SearchArmLike | None = None
    knowsys_arm: _SearchArmLike | None = None
    memory_arm: _SearchArmLike | None = None
    #: DELIVER-stage collaborators (Slice 2B). ``knowsys_writeback`` is a
    #: ``KnowsysWritebackClient`` (non-fatal note write-back); ``qdrant_upserter``
    #: is a ``QdrantClaimUpserter`` (claim-embedding upsert). Both default to
    #: ``None`` so ``build_graph`` degrades cleanly when they are absent —
    #: DELIVER skips the corresponding write path (see ``run_deliver``).
    knowsys_writeback: Any | None = None
    qdrant_upserter: Any | None = None
    scope_constraints: str = ""
    settings: Any = None  # rigpa_gnosis.settings.GnosisSettings when populated
    publish_events: bool = True
    #: Extra kwargs forwarded to individual ``run_*`` shims. Kept as a
    #: dict so future slices can add per-node knobs without breaking
    #: existing call sites.
    extra_node_kwargs: dict[str, dict[str, Any]] = field(default_factory=dict)


# --- Checkpointer factory ---------------------------------------------------


def make_checkpointer(
    path: Path | str | None = None,
) -> BaseCheckpointSaver:
    """Return a LangGraph checkpointer for the given persistence mode.

    Parameters
    ----------
    path:
        Filesystem path for the SQLite checkpoint DB. When ``None``, an
        in-memory :class:`MemorySaver` is returned (default; suitable
        for tests and single-invocation runs). Otherwise an
        :class:`AsyncSqliteSaver` bound to ``path`` is returned.

    Notes
    -----
    ``AsyncSqliteSaver`` opens a connection lazily — the file is not
    created until the first checkpoint write. The parent directory must
    exist; we do not ``mkdir -p`` because production deployments should
    provision the checkpoint directory explicitly (via systemd
    ``StateDirectory`` or a container volume).
    """
    if path is None:
        log.debug("gnosis.graph.checkpointer.memory")
        return MemorySaver()

    # Deferred import so ``langgraph-checkpoint-sqlite`` is only a
    # hard-runtime dependency when persistence is actually requested.
    # In-memory tests must stay import-clean even when the extra is
    # unavailable in a stripped environment.
    from langgraph.checkpoint.sqlite.aio import (  # noqa: WPS433
        AsyncSqliteSaver,
    )

    resolved = str(Path(path))
    log.info("gnosis.graph.checkpointer.sqlite", extra={"path": resolved})
    # ``from_conn_string`` returns an async context manager in newer
    # releases; older releases return the saver directly. We normalise
    # to the saver instance here so the graph builder stays sync.
    saver: Any = AsyncSqliteSaver.from_conn_string(resolved)
    # If ``from_conn_string`` returns a CM, enter it eagerly. The
    # ``__enter__`` (sync) fallback is preserved for older APIs.
    if hasattr(saver, "__aenter__"):
        # We cannot await here (sync function). The caller owns the
        # lifecycle in this case; return the CM as-is and let the
        # graph builder ``async with`` it.
        return saver  # type: ignore[return-value]
    return saver


# --- Graph builder ----------------------------------------------------------


def _bind(
    fn: Callable[..., Awaitable[dict[str, Any]]],
    /,
    **kwargs: Any,
) -> Callable[[GnosisState], Awaitable[dict[str, Any]]]:
    """Bind ``fn``'s keyword-only collaborators, dropping ``None`` values.

    LangGraph passes only ``state`` to nodes. Every ``run_*`` shim uses
    keyword-only args with sensible defaults, so passing ``None``
    explicitly would defeat those defaults (e.g. VALIDATE's required
    ``embedding_service``). We filter ``None`` values here.
    """
    non_none = {k: v for k, v in kwargs.items() if v is not None}
    bound = functools.partial(fn, **non_none)

    async def _node(state: GnosisState) -> dict[str, Any]:
        # Explicit awaitable wrapper so LangGraph sees a coroutine
        # function (not a partial, which can trip introspection).
        return await bound(state)

    _node.__name__ = getattr(fn, "__name__", "gnosis_node")
    return _node


def build_graph(
    deps: PipelineDependencies,
    *,
    checkpointer: BaseCheckpointSaver | None = None,
) -> Any:
    """Compile the six-stage Gnosis research pipeline.

    Parameters
    ----------
    deps:
        Collaborator bundle. Nodes with missing required collaborators
        will surface their own errors at runtime (documented per node).
    checkpointer:
        Optional LangGraph checkpointer. When omitted, the graph runs
        without checkpointing — appropriate for tests that never resume.
        Production callers should pass ``make_checkpointer(path)``.

    Returns
    -------
    The compiled ``StateGraph`` (LangGraph returns a ``CompiledGraph``).
    Callers invoke it with ``await graph.ainvoke(state, config)``.
    """
    per_node = deps.extra_node_kwargs

    scope_node = _bind(
        run_scope,
        logos=deps.logos,
        session=deps.session,
        constraints=deps.scope_constraints,
        publish_event=deps.publish_events,
        **per_node.get("scope", {}),
    )
    search_node = _bind(
        run_search,
        open_web=deps.open_web_arm,
        knowsys=deps.knowsys_arm,
        memory=deps.memory_arm,
        session=deps.session,
        publish_event=deps.publish_events,
        **per_node.get("search", {}),
    )
    synthesize_node = _bind(
        run_synthesize,
        embedding_service=deps.embedding_service,
        publish_event=deps.publish_events,
        **per_node.get("synthesize", {}),
    )
    # VALIDATE requires an embedding_service; we still forward via _bind
    # so tests can inject a mock. If deps.embedding_service is None,
    # run_validate will raise its own error with actionable context.
    validate_node = _bind(
        run_validate,
        embedding_service=deps.embedding_service,
        settings=deps.settings,
        publish_event=deps.publish_events,
        **per_node.get("validate", {}),
    )
    critique_node = _bind(
        run_critique,
        logos=deps.logos,
        publish_event=deps.publish_events,
        **per_node.get("critique", {}),
    )
    # Merge (rather than double-pass) so an explicit ``extra_node_kwargs``
    # entry for a collaborator overrides the bundle-derived default instead
    # of raising a duplicate-keyword ``TypeError``.
    deliver_kwargs: dict[str, Any] = {
        "session": deps.session,
        "knowsys_client": deps.knowsys_writeback,
        "qdrant_upserter": deps.qdrant_upserter,
        "publish_event": deps.publish_events,
    }
    deliver_kwargs.update(per_node.get("deliver", {}))
    deliver_node = _bind(run_deliver, **deliver_kwargs)
    # ARGUE (Slice C.3): claim→claim argument-graph extraction. Runs
    # after DELIVER so it operates on the finalised claim set. Gated by
    # ``settings.phase_4_live_model`` inside the node — degrades to an
    # empty edge list when the flag is off or the gateway fails.
    argue_node = _bind(
        run_argue,
        settings=deps.settings,
        publish_event=deps.publish_events,
        **per_node.get("argue", {}),
    )

    graph: StateGraph = StateGraph(GnosisState)
    graph.add_node("stage_scope", scope_node)
    graph.add_node("stage_search", search_node)
    graph.add_node("stage_synthesize", synthesize_node)
    graph.add_node("stage_validate", validate_node)
    graph.add_node("stage_critique", critique_node)
    graph.add_node("stage_deliver", deliver_node)
    graph.add_node("stage_argue", argue_node)

    graph.add_edge(START, "stage_scope")
    graph.add_edge("stage_scope", "stage_search")
    graph.add_edge("stage_search", "stage_synthesize")
    graph.add_edge("stage_synthesize", "stage_validate")
    graph.add_edge("stage_validate", "stage_critique")
    graph.add_edge("stage_critique", "stage_deliver")
    graph.add_edge("stage_deliver", "stage_argue")
    graph.add_edge("stage_argue", END)

    if checkpointer is not None:
        return graph.compile(checkpointer=checkpointer)
    return graph.compile()


def _build_qdrant_upserter(settings: Any) -> Any | None:
    """Construct a :class:`QdrantClaimUpserter` from settings, or ``None``.

    DEFENSIVE: a research run must never hard-fail at import/startup because
    of Qdrant. If ``qdrant-client`` is not installed, or the async client
    cannot be built from settings, we log a warning and return ``None`` so
    DELIVER skips the upsert (degraded env / tests). On Collosus (Qdrant up)
    the happy path returns a live upserter.
    """
    try:
        from qdrant_client import AsyncQdrantClient  # noqa: PLC0415

        from rigpa_gnosis.services.qdrant_upserter import (  # noqa: PLC0415
            QdrantClaimUpserter,
        )

        url = getattr(settings, "qdrant_url", None)
        collection = getattr(settings, "qdrant_collection_name", "rigpa_gnosis")
        client = AsyncQdrantClient(url=url) if url else AsyncQdrantClient()
        return QdrantClaimUpserter(client=client, collection_name=collection)
    except Exception:  # noqa: BLE001 — Qdrant is on-cluster; degrade, never crash
        log.warning("gnosis.graph.qdrant_upserter_unavailable", exc_info=True)
        return None


def _build_knowsys_writeback(settings: Any) -> Any | None:
    """Construct a :class:`KnowsysWritebackClient` from settings, or ``None``.

    Construction is pure (no network), so failures here only stem from a
    missing dependency chain; degrade to ``None`` (DELIVER skips write-back).
    """
    try:
        from rigpa_gnosis.services.knowsys_writeback import (  # noqa: PLC0415
            KnowsysWritebackClient,
        )

        return KnowsysWritebackClient(
            endpoint_url=getattr(
                settings, "knowsys_writeback_url", "http://localhost:8011/notes"
            ),
            timeout_seconds=getattr(
                settings, "knowsys_writeback_timeout_seconds", 5.0
            ),
        )
    except Exception:  # noqa: BLE001 — non-fatal write-back; degrade cleanly
        log.warning("gnosis.graph.knowsys_writeback_unavailable", exc_info=True)
        return None


def build_pipeline_dependencies(
    *,
    settings: Any,
    logos: _LOGOSLike | None = None,
    embedding_service: LocalEmbeddingService | None = None,
    session: AsyncSession | None = None,
    knowsys_auth_token: str | None = None,
    knowsys_writeback: Any | None = None,
    qdrant_upserter: Any | None = None,
    scope_constraints: str = "",
    publish_events: bool = True,
) -> PipelineDependencies:
    """Assemble the production :class:`PipelineDependencies` bundle.

    This is the natural graph-construction seam for a real research run:
    a research entrypoint resolves the runtime collaborators (LOGOS, the
    embedding service, a DB session) and hands them here alongside the
    :class:`~rigpa_gnosis.settings.GnosisSettings`. The factory populates
    the live ``knowsys`` SEARCH arm from settings while leaving
    ``open_web`` and ``gnosis_memory`` as ``None`` — the SEARCH node
    falls back to their Slice-4.4 stubs, which are still genuinely
    blocked (open-web MCP + governance token minting; the Qdrant upsert
    subscriber). Every field stays injectable so tests can substitute
    fakes.

    NOTE (wiring): as of this slice the pipeline is only invoked via
    tests — there is no live research entrypoint calling
    :func:`build_graph` yet. This factory is the seam that entrypoint
    will call; wiring it here keeps the ``knowsys`` arm's construction in
    one place so the eventual entrypoint is a thin adapter.
    """
    # Deferred import so ``graph`` stays importable without the arm's
    # httpx dependency chain when a caller only needs ``build_graph``.
    from rigpa_gnosis.pipeline.arms import KnowsysSearchArm

    knowsys_arm = KnowsysSearchArm.from_settings(
        settings,
        auth_token=knowsys_auth_token,
    )

    # DELIVER collaborators (Slice 2B). Accept pre-constructed instances
    # (tests / explicit wiring) or construct from settings. The Qdrant
    # construction is defensively guarded so a degraded env leaves the
    # upserter ``None`` (DELIVER then skips the upsert) rather than raising.
    if knowsys_writeback is None:
        knowsys_writeback = _build_knowsys_writeback(settings)
    if qdrant_upserter is None:
        qdrant_upserter = _build_qdrant_upserter(settings)

    return PipelineDependencies(
        logos=logos,
        embedding_service=embedding_service,
        session=session,
        knowsys_arm=knowsys_arm,
        knowsys_writeback=knowsys_writeback,
        qdrant_upserter=qdrant_upserter,
        scope_constraints=scope_constraints,
        settings=settings,
        publish_events=publish_events,
    )
