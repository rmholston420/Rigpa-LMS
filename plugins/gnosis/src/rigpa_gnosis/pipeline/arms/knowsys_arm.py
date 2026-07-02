"""Knowsys SEARCH arm — live dense retrieval over the caller's notes.

The Slice-4.4 SEARCH supervisor fans a :class:`SubTask` out across three
arms; the ``knowsys`` arm was a hard-fail stub until Slices 4.5–4.6 made
Knowsys retrieval real. This module lights that arm up.

Transport (spec decision — Option 1)
------------------------------------
The arm does an in-process ``httpx`` POST to the live Knowsys search
router (``POST {base_url}/api/v1/knowsys/search``) rather than importing
the retrieval service directly. This respects ADR-007's ban on direct
cross-plugin imports (it goes over the HTTP boundary) and reuses the
fully-wired retrieval path — the gnosis-provided ``EmbeddingService`` is
already bound to that endpoint at kernel startup (Slice 4.6). It mirrors
the exact pattern :mod:`rigpa_gnosis.services.knowsys_writeback` already
uses against ``/notes``: an **owned** :class:`httpx.AsyncClient` per
call, non-fatal on any failure.

The MCP endpoint + governance token flow (Slice 4.M / Phase 1) would
block this arm on the same thing blocking ``open_web``; the arm's
``SubTask -> list[SearchResult]`` contract is transport-agnostic, so the
transport can be swapped for MCP later without touching callers.

Non-fatal contract
------------------
Any transport error, timeout, non-200 response, malformed body, or a
``degraded=true`` envelope is logged as ``knowsys_arm_failed`` and the
offending query contributes **no** results. The arm never raises into
the SEARCH supervisor — the supervisor's own degraded handling (a raised
or empty arm marks ``source_degraded``) still applies, so a fully failed
arm degrades the source exactly like the stub did, but a working arm
avoids that. Mirrors the writeback client's fail-open stance.

Auth
----
The live ``/search`` router is gated by JWT auth middleware and returns
HTTP 401 without a valid ``Authorization: Bearer <token>`` header. Auth
mirrors the writeback client's deferred-auth stance only in its
*default*: with no token the header is omitted (the dev path, before the
governance token issuer lands). A token can be injected through any of
three paths, all of which reach the actual outgoing request header:

* the ``auth_token`` constructor argument;
* the ``knowsys_search_auth_token`` setting (env
  ``RIGPA_PLUGIN_GNOSIS_KNOWSYS_SEARCH_AUTH_TOKEN``), read by
  :meth:`KnowsysSearchArm.from_settings`;
* ``build_pipeline_dependencies(knowsys_auth_token=...)``, which forwards
  to ``from_settings``;
* post-construction assignment to the public :attr:`auth_token` property
  (``arm.auth_token = token``).

The token is read from ``self._auth_token`` at request-build time, so
the public property setter and every injection path above land on the
same field.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import httpx
import structlog

from rigpa_gnosis.pipeline.nodes.search import _result_id_for
from rigpa_gnosis.pipeline.schemas import SearchResult

if TYPE_CHECKING:  # pragma: no cover — type hints only
    from rigpa_gnosis.pipeline.schemas import SubTask
    from rigpa_gnosis.settings import GnosisSettings

log = structlog.get_logger(__name__)

__all__ = ["KnowsysSearchArm"]

#: ``SearchResult.title`` / ``.snippet`` upper bounds (kept in sync with
#: the pydantic ``max_length`` on the schema fields). Knowsys already
#: snippets its bodies, but a hostile or future note could exceed these,
#: so the arm truncates defensively rather than letting validation raise.
_TITLE_MAX = 300
_SNIPPET_MAX = 6000


class KnowsysSearchArm:
    """Callable SEARCH arm that queries the live Knowsys retrieval endpoint.

    Structurally satisfies
    :data:`~rigpa_gnosis.pipeline.nodes.search.SearchArm`
    (``async (SubTask) -> list[SearchResult]``) so it drops straight into
    ``PipelineDependencies.knowsys_arm`` / ``ResearchSearchNode(knowsys=)``.

    The arm owns its :class:`httpx.AsyncClient` per call (constructed and
    closed inside :meth:`__call__`) so it has no external shutdown
    dependency — matching the non-fatal, isolated writeback precedent.
    """

    def __init__(
        self,
        *,
        endpoint_url: str,
        timeout_seconds: float,
        top_k: int = 10,
        auth_token: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Configure the arm.

        Args:
            endpoint_url: Full URL of the Knowsys search route (e.g.
                ``http://localhost:8000/api/v1/knowsys/search``).
            timeout_seconds: Per-request HTTP timeout.
            top_k: ``top_k`` sent with each query (router-bounded at 100).
            auth_token: Optional bearer token. ``None`` (default) skips
                the ``Authorization`` header — the dev path until the MCP
                token minter lands (see module docstring).
            transport: Optional httpx transport, injected by tests to
                serve canned responses without a live server. ``None``
                (default) uses httpx's real network transport.
        """
        self._endpoint_url = endpoint_url
        self._timeout_seconds = timeout_seconds
        self._top_k = top_k
        self._auth_token = auth_token
        self._transport = transport

    @property
    def auth_token(self) -> str | None:
        """The bearer token attached to each outgoing ``/search`` request.

        Exposed as a public read/write property (backed by
        ``_auth_token``) so that a caller who resolves the token *after*
        construction — e.g. ``arm = KnowsysSearchArm.from_settings(...)``
        then ``arm.auth_token = token`` — actually mutates the value the
        request-header builder reads. Assigning to a bare ``auth_token``
        attribute used to create a dead public field that ``__call__``
        never consulted, so the header silently stayed absent and the
        live router returned 401.
        """
        return self._auth_token

    @auth_token.setter
    def auth_token(self, value: str | None) -> None:
        self._auth_token = value

    @classmethod
    def from_settings(
        cls,
        settings: GnosisSettings,
        *,
        auth_token: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> KnowsysSearchArm:
        """Build an arm from :class:`GnosisSettings`.

        The production wiring seam: reads ``knowsys_search_url``,
        ``knowsys_search_timeout_seconds``, and ``knowsys_search_top_k``.

        The bearer token resolves in precedence order: the explicit
        ``auth_token`` argument (e.g. from
        ``build_pipeline_dependencies(knowsys_auth_token=...)``) wins;
        otherwise it falls back to the ``knowsys_search_auth_token``
        setting (env ``RIGPA_PLUGIN_GNOSIS_KNOWSYS_SEARCH_AUTH_TOKEN``).
        Both stay ``None`` on the dev path, so the arm omits the header
        (the deferred-auth default). ``transport`` is a test seam.
        """
        resolved_token = auth_token or getattr(
            settings, "knowsys_search_auth_token", None
        )
        return cls(
            endpoint_url=settings.knowsys_search_url,
            timeout_seconds=settings.knowsys_search_timeout_seconds,
            top_k=settings.knowsys_search_top_k,
            auth_token=resolved_token,
            transport=transport,
        )

    async def __call__(self, subtask: SubTask) -> list[SearchResult]:
        """Run the sub-task's query set against Knowsys and map the hits.

        Uses ``subtask.search_queries`` when the planner seeded any,
        otherwise falls back to the single ``subtask.question``. Results
        are de-duplicated within the arm by ``result_id`` (so the same
        note surfacing from two queries collapses to one), and the
        ``result_id`` is computed with the SEARCH node's own
        :func:`_result_id_for` so cross-arm dedup in ``_rank_and_dedup``
        still holds.
        """
        queries = subtask.search_queries or [subtask.question]
        headers = (
            {"Authorization": f"Bearer {self._auth_token}"}
            if self._auth_token
            else None
        )

        deduped: dict[str, SearchResult] = {}
        async with httpx.AsyncClient(
            timeout=self._timeout_seconds,
            transport=self._transport,
        ) as client:
            for query in queries:
                for hit in await self._search_one(client, query, headers, subtask):
                    result = self._map_hit(hit)
                    if result is not None and result.result_id not in deduped:
                        deduped[result.result_id] = result

        return list(deduped.values())

    async def _search_one(
        self,
        client: httpx.AsyncClient,
        query: str,
        headers: dict[str, str] | None,
        subtask: SubTask,
    ) -> list[dict[str, object]]:
        """POST one query; return the raw hit dicts or ``[]`` (non-fatal).

        Returns an empty list on any transport error, timeout, non-200
        status, malformed body, or ``degraded=true`` envelope, logging
        ``knowsys_arm_failed`` with the reason. Never raises.
        """
        try:
            response = await client.post(
                self._endpoint_url,
                json={"query": query, "top_k": self._top_k},
                headers=headers,
            )
        except httpx.HTTPError as exc:
            log.warning(
                "knowsys_arm_failed",
                reason="transport_error",
                error_class=type(exc).__name__,
                subtask_id=subtask.id,
                endpoint_url=self._endpoint_url,
            )
            return []

        if response.status_code != 200:
            log.warning(
                "knowsys_arm_failed",
                reason="non_200",
                status_code=response.status_code,
                subtask_id=subtask.id,
                endpoint_url=self._endpoint_url,
            )
            return []

        try:
            payload = response.json()
        except ValueError:
            log.warning(
                "knowsys_arm_failed",
                reason="bad_json",
                subtask_id=subtask.id,
                endpoint_url=self._endpoint_url,
            )
            return []

        if not isinstance(payload, dict):
            log.warning(
                "knowsys_arm_failed",
                reason="bad_envelope",
                subtask_id=subtask.id,
                endpoint_url=self._endpoint_url,
            )
            return []

        if payload.get("degraded") is True:
            # Sparse-only retrieval — treat as no usable evidence for this
            # query so the supervisor can surface the source as degraded.
            log.warning(
                "knowsys_arm_failed",
                reason="degraded",
                subtask_id=subtask.id,
                endpoint_url=self._endpoint_url,
            )
            return []

        results = payload.get("results")
        if not isinstance(results, list):
            return []
        return [hit for hit in results if isinstance(hit, dict)]

    def _map_hit(self, hit: dict[str, object]) -> SearchResult | None:
        """Map one Knowsys ``SearchHit`` envelope to a ``SearchResult``.

        Returns ``None`` if the hit lacks a usable ``note_id`` (defensive
        — a malformed hit must not poison the whole query).
        """
        note_id = hit.get("note_id")
        if note_id is None or str(note_id) == "":
            return None
        note_id_str = str(note_id)
        url = f"knowsys://{note_id_str}"

        raw_score = hit.get("score", 0.0)
        try:
            score = float(raw_score)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            score = 0.0

        title = str(hit.get("title", ""))[:_TITLE_MAX]
        snippet = str(hit.get("snippet", ""))[:_SNIPPET_MAX]

        return SearchResult(
            result_id=_result_id_for(url, "knowsys"),
            source="knowsys",
            url=url,
            title=title,
            snippet=snippet,
            relevance_score=max(0.0, min(1.0, score)),
            credibility_score=0.0,
            retrieved_at=datetime.now(UTC).isoformat(),
        )
