"""
rigpa.domains.gnosis.pipeline — live entrypoint for the Gnosis research graph.

Slice 2B: the live, JWT-gated ``POST /api/v1/gnosis/research`` endpoint now
runs the plugin's real 6-stage LangGraph
(``rigpa_gnosis.pipeline.graph``): SCOPE → SEARCH → SYNTHESIZE → VALIDATE →
CRITIQUE → DELIVER. The knowsys SEARCH arm authenticates with the CALLER'S
bearer token (captured in the router, threaded here as
``knowsys_auth_token``), and DELIVER is wired to its collaborators (DB
session + knowsys write-back + Qdrant claim-embedding upsert) via
``build_pipeline_dependencies``.

The ``rigpa_gnosis`` plugin is not importable from the backend package by
default (it lives under ``plugins/gnosis`` and is only on the path in the
live app / plugin test env). Every plugin touchpoint is therefore a thin,
lazily-importing module-level wrapper — this keeps this module import-clean
in the backend test env AND gives tests a single stable seam to patch.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Optional

import structlog

from rigpa.core.database import get_session_factory
from rigpa.domains.gnosis.schemas import ResearchJob, ResearchStatus

log = structlog.get_logger(__name__)

_jobs: Dict[str, ResearchJob] = {}


def get_job(job_id: str) -> Optional[ResearchJob]:
    return _jobs.get(job_id)


# --- Lazily-imported plugin seams (patchable in tests) ----------------------


def build_pipeline_dependencies(*args: Any, **kwargs: Any) -> Any:
    from rigpa_gnosis.pipeline.graph import build_pipeline_dependencies as _fn

    return _fn(*args, **kwargs)


def build_graph(*args: Any, **kwargs: Any) -> Any:
    from rigpa_gnosis.pipeline.graph import build_graph as _fn

    return _fn(*args, **kwargs)


def make_checkpointer(*args: Any, **kwargs: Any) -> Any:
    from rigpa_gnosis.pipeline.graph import make_checkpointer as _fn

    return _fn(*args, **kwargs)


def new_initial_state(*args: Any, **kwargs: Any) -> Any:
    from rigpa_gnosis.pipeline.state import new_initial_state as _fn

    return _fn(*args, **kwargs)


def _gnosis_settings() -> Any:
    from rigpa_gnosis.settings import GnosisSettings

    return GnosisSettings()


# --- Result mapping ---------------------------------------------------------


def _map_result(result: dict[str, Any]) -> dict[str, Any]:
    """Map a completed ``GnosisState`` to a JSON-safe ``result_json`` dict.

    Prefers the DELIVER ``final`` :class:`ResearchReport` (title,
    executive_summary, sections, claims, knowsys_note_id) and also surfaces
    the SYNTHESIZE prose and the SEARCH ``all_sources`` (including knowsys
    hits) so the live proof can assert the knowsys arm + write-back flowed
    through the graph with the caller's token.
    """
    final = result.get("final")
    synthesis = result.get("synthesis")
    sources = result.get("all_sources") or []

    out: dict[str, Any] = {"degraded": result.get("source_degraded")}

    if synthesis is not None:
        out["synthesis"] = getattr(synthesis, "synthesis_prose", "")

    if final is not None:
        out["title"] = final.title
        out["executive_summary"] = final.executive_summary
        out["knowsys_note_id"] = final.knowsys_note_id
        out["sections"] = [
            {"heading": s.heading, "prose": s.prose} for s in final.sections
        ]
        out["claims"] = [
            {
                "claim_id": c.claim_id,
                "text": c.text,
                "citation_index": c.citation_index,
            }
            for c in final.claims
        ]
        # Layer 3 (Slice C.3): additive argument-graph block. Nodes are
        # the finalised claims; edges are the ARGUE-stage claim→claim
        # relationships. ``claim_edges`` defaults to an empty list, so
        # pre-C.3 runs simply emit an empty edge set.
        claim_edges = getattr(final, "claim_edges", []) or []
        out["graph"] = {
            "nodes": [
                {"id": c.claim_id, "text": c.text} for c in final.claims
            ],
            "edges": [
                {
                    "source": e.source_claim_id,
                    "target": e.target_claim_id,
                    "relation": e.relation,
                    "rationale": e.rationale,
                }
                for e in claim_edges
            ],
        }
    elif synthesis is not None:
        out["claims"] = [
            {
                "claim_id": c.claim_id,
                "text": c.text,
                "citation_index": c.citation_index,
            }
            for c in synthesis.claims
        ]

    out["sources"] = [
        {
            "source": s.source,
            "url": s.url,
            "title": s.title,
            "snippet": s.snippet,
            "relevance_score": s.relevance_score,
            "credibility_score": s.credibility_score,
        }
        for s in sources
    ]
    return out


async def run_research_pipeline(
    job_id: str,
    question: str,
    user_id: str,
    store_to_memory: bool = True,
    on_update: Optional[Callable[[ResearchJob], None]] = None,
    knowsys_auth_token: str | None = None,
    embedding_service: Any | None = None,
) -> None:
    """Run the plugin 6-stage research graph for one job.

    ``knowsys_auth_token`` is the caller's raw bearer, captured in the
    router and threaded into the knowsys SEARCH arm (non-fatal: absent →
    the arm falls back to env/unauth and returns ``[]``).
    ``embedding_service`` is the app-startup singleton
    (``app.state.embedding_service``) reused for SYNTHESIZE + VALIDATE.
    """
    job = _jobs[job_id]
    try:
        job.status = ResearchStatus.running

        gnosis_settings = _gnosis_settings()
        session_factory = get_session_factory()

        async with session_factory() as session:
            deps = build_pipeline_dependencies(
                settings=gnosis_settings,
                embedding_service=embedding_service,
                session=session,
                knowsys_auth_token=knowsys_auth_token,
                logos=None,
            )
            graph = build_graph(
                deps,
                checkpointer=make_checkpointer(
                    getattr(gnosis_settings, "checkpoint_db_path", None)
                ),
            )
            state = new_initial_state(question, thread_id=job_id)
            result = await graph.ainvoke(
                state, config={"configurable": {"thread_id": job_id}}
            )
            await session.commit()

        result_json = _map_result(result)
        job.result_json = result_json
        job.synthesis = result_json.get("synthesis") or ""
        job.status = ResearchStatus.completed
        log.info(
            "gnosis_research_complete",
            job_id=job_id,
            knowsys_note_id=result_json.get("knowsys_note_id"),
            degraded=result_json.get("degraded"),
        )
    except Exception as exc:
        job.status = ResearchStatus.failed
        job.error = str(exc)
        log.error("gnosis_research_failed", job_id=job_id, error=str(exc))
    finally:
        if on_update:
            on_update(job)
