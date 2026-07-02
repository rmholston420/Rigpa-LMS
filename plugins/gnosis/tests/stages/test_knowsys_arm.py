"""Tests for the live ``knowsys`` SEARCH arm (Slices 4.5–4.6 follow-on).

The arm POSTs each sub-task query to the Knowsys ``/search`` router and
maps the hit envelope to :class:`SearchResult`. These tests drive it
with an :class:`httpx.MockTransport` so no live server (or fastembed)
is required. They pin the mapping contract, the fail-open (non-fatal)
behaviour, within-arm dedup, and the cross-arm ``result_id`` convention.
"""

from __future__ import annotations

import httpx
import pytest
from rigpa_gnosis.pipeline.arms import KnowsysSearchArm
from rigpa_gnosis.pipeline.graph import (
    PipelineDependencies,
    build_pipeline_dependencies,
)
from rigpa_gnosis.pipeline.nodes.search import _result_id_for
from rigpa_gnosis.pipeline.schemas import SubTask
from rigpa_gnosis.settings import GnosisSettings

ENDPOINT = "http://localhost:8000/api/v1/knowsys/search"

NOTE_A = "11111111-1111-1111-1111-111111111111"
NOTE_B = "22222222-2222-2222-2222-222222222222"


def _hit(note_id: str, *, title: str = "T", score: float = 0.5, snippet: str = "S") -> dict:
    return {"note_id": note_id, "title": title, "score": score, "snippet": snippet}


def _envelope(results: list[dict], *, degraded: bool = False) -> dict:
    return {
        "results": results,
        "retrieval_duration_ms": 12,
        "degraded": degraded,
        "stage_timings_ms": {},
    }


def _arm_with(handler, **kwargs) -> KnowsysSearchArm:
    return KnowsysSearchArm(
        endpoint_url=ENDPOINT,
        timeout_seconds=5.0,
        transport=httpx.MockTransport(handler),
        **kwargs,
    )


# ---------------------------------------------------------------------------
# happy-path mapping
# ---------------------------------------------------------------------------


async def test_maps_hits_to_search_results() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_envelope([_hit(NOTE_A, title="Rigpa", score=0.83)]))

    arm = _arm_with(handler)
    subtask = SubTask(id="task_1", question="What is rigpa?", search_queries=["rigpa"])

    results = await arm(subtask)

    assert len(results) == 1
    r = results[0]
    assert r.source == "knowsys"
    assert r.url == f"knowsys://{NOTE_A}"
    assert r.title == "Rigpa"
    assert r.relevance_score == pytest.approx(0.83)
    assert r.credibility_score == 0.0
    assert r.retrieved_at  # ISO-8601 UTC string populated
    assert r.retrieved_at.endswith("+00:00")


async def test_score_clamped_to_unit_interval() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=_envelope([_hit(NOTE_A, score=1.7), _hit(NOTE_B, score=-0.4)]),
        )

    arm = _arm_with(handler)
    results = await arm(SubTask(id="t", question="q", search_queries=["a"]))

    by_url = {r.url: r for r in results}
    assert by_url[f"knowsys://{NOTE_A}"].relevance_score == 1.0
    assert by_url[f"knowsys://{NOTE_B}"].relevance_score == 0.0


async def test_snippet_and_title_truncated() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=_envelope([_hit(NOTE_A, title="x" * 400, snippet="y" * 7000)]),
        )

    arm = _arm_with(handler)
    (result,) = await arm(SubTask(id="t", question="q", search_queries=["a"]))

    assert len(result.title) == 300
    assert len(result.snippet) == 6000


async def test_falls_back_to_question_when_no_queries() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        seen.append(json.loads(request.content)["query"])
        return httpx.Response(200, json=_envelope([_hit(NOTE_A)]))

    arm = _arm_with(handler)
    await arm(SubTask(id="t", question="fallback question", search_queries=[]))

    assert seen == ["fallback question"]


# ---------------------------------------------------------------------------
# non-fatal contract
# ---------------------------------------------------------------------------


async def test_non_200_returns_empty_without_raising() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"detail": "unbound"})

    arm = _arm_with(handler)
    assert await arm(SubTask(id="t", question="q", search_queries=["a"])) == []


async def test_transport_error_returns_empty_without_raising() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    arm = _arm_with(handler)
    assert await arm(SubTask(id="t", question="q", search_queries=["a"])) == []


async def test_degraded_envelope_returns_empty() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_envelope([_hit(NOTE_A)], degraded=True))

    arm = _arm_with(handler)
    assert await arm(SubTask(id="t", question="q", search_queries=["a"])) == []


async def test_bad_json_returns_empty() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not json")

    arm = _arm_with(handler)
    assert await arm(SubTask(id="t", question="q", search_queries=["a"])) == []


# ---------------------------------------------------------------------------
# dedup + cross-arm result_id convention
# ---------------------------------------------------------------------------


async def test_same_note_from_two_queries_collapses() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_envelope([_hit(NOTE_A)]))

    arm = _arm_with(handler)
    subtask = SubTask(id="t", question="q", search_queries=["q1", "q2"])

    results = await arm(subtask)

    assert len(results) == 1


async def test_result_id_matches_node_dedup_convention() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_envelope([_hit(NOTE_A)]))

    arm = _arm_with(handler)
    (result,) = await arm(SubTask(id="t", question="q", search_queries=["a"]))

    assert result.result_id == _result_id_for(f"knowsys://{NOTE_A}", "knowsys")


async def test_malformed_hit_without_note_id_is_skipped() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=_envelope([{"title": "no id", "score": 0.5, "snippet": "s"}, _hit(NOTE_A)]),
        )

    arm = _arm_with(handler)
    results = await arm(SubTask(id="t", question="q", search_queries=["a"]))

    assert len(results) == 1
    assert results[0].url == f"knowsys://{NOTE_A}"


# ---------------------------------------------------------------------------
# auth header injection
# ---------------------------------------------------------------------------


async def test_auth_token_sets_bearer_header() -> None:
    seen: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json=_envelope([_hit(NOTE_A)]))

    arm = _arm_with(handler, auth_token="tok123")  # noqa: S106 — test-only token
    await arm(SubTask(id="t", question="q", search_queries=["a"]))

    assert seen["auth"] == "Bearer tok123"


async def test_no_auth_token_omits_header() -> None:
    seen: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json=_envelope([_hit(NOTE_A)]))

    arm = _arm_with(handler)
    await arm(SubTask(id="t", question="q", search_queries=["a"]))

    assert seen["auth"] is None


async def test_auth_token_assigned_after_construction_reaches_header() -> None:
    """Direct attribute assignment must reach the outgoing header.

    Regression: ``arm.auth_token = token`` used to set a dead public
    attribute the request builder never read (it reads ``_auth_token``),
    so the live 401-gated router still rejected the call. The public
    property now backs ``_auth_token``.
    """
    seen: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json=_envelope([_hit(NOTE_A)]))

    arm = _arm_with(handler)
    arm.auth_token = "assigned-tok"  # noqa: S105 — test-only token
    assert arm.auth_token == "assigned-tok"  # noqa: S105 — test-only token
    await arm(SubTask(id="t", question="q", search_queries=["a"]))

    assert seen["auth"] == "Bearer assigned-tok"


async def test_from_settings_token_reaches_header() -> None:
    """A token carried on the settings field must reach the header."""
    seen: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json=_envelope([_hit(NOTE_A)]))

    settings = GnosisSettings(knowsys_search_auth_token="settings-tok")  # noqa: S106
    arm = KnowsysSearchArm.from_settings(settings, transport=httpx.MockTransport(handler))
    assert arm.auth_token == "settings-tok"  # noqa: S105 — test-only token
    await arm(SubTask(id="t", question="q", search_queries=["a"]))

    assert seen["auth"] == "Bearer settings-tok"


async def test_from_settings_explicit_token_overrides_settings() -> None:
    """Explicit ``auth_token`` wins over the settings field."""
    seen: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json=_envelope([_hit(NOTE_A)]))

    settings = GnosisSettings(knowsys_search_auth_token="settings-tok")  # noqa: S106
    arm = KnowsysSearchArm.from_settings(
        settings,
        auth_token="explicit-tok",  # noqa: S106 — test-only token
        transport=httpx.MockTransport(handler),
    )
    await arm(SubTask(id="t", question="q", search_queries=["a"]))

    assert seen["auth"] == "Bearer explicit-tok"


async def test_build_pipeline_dependencies_token_reaches_header() -> None:
    """A token passed to ``build_pipeline_dependencies`` must reach the header.

    This is the production caller's path: the entrypoint hands a minted
    bearer token to ``build_pipeline_dependencies(knowsys_auth_token=...)``.
    We assert on the *actual* outgoing request by swapping a mock
    transport onto the constructed arm.
    """
    seen: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json=_envelope([_hit(NOTE_A)]))

    settings = GnosisSettings()
    deps = build_pipeline_dependencies(
        settings=settings,
        knowsys_auth_token="deps-tok",  # noqa: S106 — test-only token
    )
    arm = deps.knowsys_arm
    assert isinstance(arm, KnowsysSearchArm)
    assert arm.auth_token == "deps-tok"  # noqa: S105 — test-only token
    arm._transport = httpx.MockTransport(handler)
    await arm(SubTask(id="t", question="q", search_queries=["a"]))

    assert seen["auth"] == "Bearer deps-tok"


# ---------------------------------------------------------------------------
# production wiring seam
# ---------------------------------------------------------------------------


def test_from_settings_reads_config() -> None:
    settings = GnosisSettings()
    arm = KnowsysSearchArm.from_settings(settings)

    assert arm._endpoint_url == settings.knowsys_search_url
    assert arm._timeout_seconds == settings.knowsys_search_timeout_seconds
    assert arm._top_k == settings.knowsys_search_top_k


def test_build_pipeline_dependencies_populates_knowsys_arm() -> None:
    settings = GnosisSettings()
    deps = build_pipeline_dependencies(settings=settings)

    assert isinstance(deps, PipelineDependencies)
    assert isinstance(deps.knowsys_arm, KnowsysSearchArm)
    # open_web / memory stay stubs — left None for the SEARCH node fallback.
    assert deps.open_web_arm is None
    assert deps.memory_arm is None
