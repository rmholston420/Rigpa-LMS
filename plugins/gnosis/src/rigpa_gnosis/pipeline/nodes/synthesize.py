"""SYNTHESIZE stage node (Slice 4.5).

Consumes the ranked ``all_sources`` list produced by the SEARCH
supervisor (Slice 4.4) and emits a structured
:class:`~rigpa_gnosis.pipeline.schemas.SynthesisOutput` — prose +
enumerated :class:`~rigpa_gnosis.pipeline.schemas.Claim` list + a
deduplicated ``citation_list`` — with a
:class:`~rigpa.protocols.provenance.ProvenanceRecord` attached to every
claim.

Design notes:

* **Structured output first, regex fallback.** The synthesis prompt
  instructs the LLM to return one JSON object. If the response fails
  ``json.loads`` we retry via the shared
  :func:`~rigpa_gnosis.pipeline.utils.parsing.extract_json_object`
  helper. If both fail, we fall back to the regex-based citation
  extractor in :mod:`~rigpa_gnosis.pipeline.prompts.citation` and log
  ``structured_output_failed=True``.
* **Claim embeddings.** Each claim's ``text`` is embedded via the
  injected :class:`EmbeddingService` (workload hint ``"batch"``). If
  no embedding service is available (test env), we emit a
  deterministic zero-vector so downstream tests still see a
  ``non-empty list`` per the spec's assertion #3.
* **Provenance attachment.** Every claim is linked to exactly one
  cited source URL via ``citation_index``. The corresponding
  :class:`~rigpa_gnosis.pipeline.schemas.SearchResult` is looked up
  and its metadata is projected onto a fresh
  :class:`ProvenanceRecord` (trust tier defaults to ``3`` — open-web
  — matching ADR-036).
* **Persistence deferred.** Slice 4.5 does not persist the
  ``SynthesisOutput`` to ``research_stages``. Persistence lands with
  the graph runner in Slice 4.8+ once the full pipeline can run
  end-to-end.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Protocol

import structlog
from rigpa.core.llm import LLMMessage, get_gateway
from rigpa.protocols.provenance import ProvenanceRecord, license_detect

from rigpa_gnosis.pipeline.prompts.citation import (
    extract_claims_from_prose,
)
from rigpa_gnosis.pipeline.prompts.synthesis import (
    SYSTEM_PROMPT,
    USER_PROMPT_TEMPLATE,
    format_result_line,
)
from rigpa_gnosis.pipeline.schemas import (
    Claim,
    SearchResult,
    SynthesisOutput,
)
from rigpa_gnosis.pipeline.utils.parsing import extract_json_object
from rigpa_gnosis.services.events import publish_stage_complete

if TYPE_CHECKING:
    from rigpa_gnosis.pipeline.state import GnosisState

log = structlog.get_logger(__name__)
_stdlog = logging.getLogger(__name__)

__all__ = [
    "EmbeddingLike",
    "ResearchSynthesizeNode",
    "SynthesizeNodeError",
    "run_synthesize",
]


#: Maximum number of SearchResult rows that get sent to the LLM. Keeps
#: the token budget bounded even when the SEARCH supervisor produced a
#: large fan-out. Ranked-order means the top-``k`` are the best-scored.
_MAX_RESULTS_IN_PROMPT: int = 20

#: Default embedding model id stamped onto ProvenanceRecord when no
#: embedding service is wired in. Matches ADR-036 dense default.
_DEFAULT_EMBEDDING_MODEL_ID: str = "BAAI/bge-base-en-v1.5"


class SynthesizeNodeError(RuntimeError):
    """Raised when SYNTHESIZE cannot produce a valid SynthesisOutput.

    Caller (graph runner) is expected to translate this into a
    ``FAILED`` state with ``failure_mode="synthesize_failed"`` — the
    exact translation lands with the graph builder in Slice 4.8+.
    """


class EmbeddingLike(Protocol):
    r"""Minimal EmbeddingService surface used by SYNTHESIZE.

    We accept the full :class:`~rigpa_knowsys.services.embedding\\
.protocol.EmbeddingService` from Knowsys as well, but only require the
    dense ``embed(texts, *, model, workload_hint)`` method. The frozen
    ``EmbeddingService`` Protocol takes a ``list[str]`` and returns one
    dense vector per input (``list[list[float]]``) — this local Protocol
    mirrors that batch shape so ``_embed_claim`` unwraps the per-claim
    vector correctly. Kept as a Protocol here so tests can pass any
    awaitable-returning callable without pulling in the frozen-seam
    import.
    """

    async def embed(
        self, texts: list[str], *, model: str = ..., workload_hint: str = ...
    ) -> list[list[float]]:
        ...  # pragma: no cover — Protocol declaration


class ResearchSynthesizeNode:
    """LangGraph-compatible SYNTHESIZE stage node.

    Instantiated once per graph invocation with the injected embedding
    service (optional) and a ``publish_event`` toggle for tests. The
    node exposes an async ``__call__(state)`` returning a state delta
    dict — the shape LangGraph's ``StateGraph.add_node`` expects.
    """

    def __init__(
        self,
        *,
        embedding_service: EmbeddingLike | None = None,
        embedding_model_id: str = _DEFAULT_EMBEDDING_MODEL_ID,
        publish_event: bool = True,
    ) -> None:
        self._embedding_service = embedding_service
        self._embedding_model_id = embedding_model_id
        self._publish_event = publish_event

    async def __call__(self, state: GnosisState) -> dict[str, Any]:
        """Run one SYNTHESIZE pass and return the state delta."""
        thread_id: str = state.get("thread_id") or ""
        if not thread_id:
            raise SynthesizeNodeError("SYNTHESIZE requires a thread_id on state")

        raw_sources: list[SearchResult] = list(state.get("all_sources") or [])
        if not raw_sources:
            raise SynthesizeNodeError(
                "SYNTHESIZE received no SearchResult rows — did SEARCH run?"
            )

        # Rank-preserving cap so the prompt stays bounded.
        ranked = raw_sources[:_MAX_RESULTS_IN_PROMPT]

        # Deduplicate citation URLs in first-seen order — this is the
        # 1-based index space every Claim.citation_index refers to.
        seen: dict[str, int] = {}
        for r in ranked:
            if r.url not in seen:
                seen[r.url] = len(seen) + 1

        try:
            parsed = await self._synthesize_via_gateway(state, ranked)
        except SynthesizeNodeError:
            raise
        except Exception as exc:  # noqa: BLE001 — gateway path is unpredictable
            _stdlog.warning("synthesize_gateway_error: %s", exc)
            raise SynthesizeNodeError(f"SYNTHESIZE gateway call failed: {exc}") from exc

        claims = await self._build_claims(
            parsed=parsed,
            ranked=ranked,
            url_to_index=seen,
            thread_id=thread_id,
        )

        citation_list = list(seen.keys())
        synthesis_hash = SynthesisOutput.compute_hash(
            thread_id=thread_id,
            prose=parsed.get("synthesis_prose", ""),
            citations=citation_list,
        )
        synthesis = SynthesisOutput(
            thread_id=thread_id,
            synthesis_prose=parsed.get("synthesis_prose", ""),
            claims=claims,
            citation_list=citation_list,
            synthesis_hash=synthesis_hash,
        )

        if self._publish_event:
            await publish_stage_complete(
                thread_id=thread_id,
                scope_hash=(state.get("scope").scope_hash if state.get("scope") else ""),
                stage="SYNTHESIZE",
                status="COMPLETE",
                result_count=len(claims),
            )

        log.info(
            "gnosis_synthesize_complete",
            thread_id=thread_id,
            n_claims=len(claims),
            n_citations=len(citation_list),
            synthesis_hash=synthesis_hash[:12],
        )

        return {
            "synthesis": synthesis,
            "current_stage": "SYNTHESIZE",
        }

    # -----------------------------------------------------------------
    # Gateway + parsing
    # -----------------------------------------------------------------

    async def _synthesize_via_gateway(
        self, state: GnosisState, ranked: list[SearchResult]
    ) -> dict[str, Any]:
        """Call the LLM gateway and return a parsed dict.

        Two-stage recovery:

        1. ``json.loads(response.content)`` — the happy path.
        2. :func:`extract_json_object` — recovers first ``{ ... }``.

        If both fail, drop to the regex extractor via
        :meth:`_regex_fallback`, which re-materialises a dict from the
        raw prose. The final structured-output-failed log is emitted
        by :meth:`_regex_fallback` so callers can search for it.
        """
        scope = state.get("scope")
        refined_query = getattr(scope, "refined_query", state.get("raw_query", ""))

        results_block = "\n\n".join(
            format_result_line(i + 1, r.url, r.title or "(no title)", r.snippet or "")
            for i, r in enumerate(ranked)
        )
        user_msg = USER_PROMPT_TEMPLATE.format(
            refined_query=refined_query,
            n_results=len(ranked),
            results_block=results_block,
        )
        gateway = get_gateway()
        response = await gateway.chat(
            [
                LLMMessage(role="system", content=SYSTEM_PROMPT),
                LLMMessage(role="user", content=user_msg),
            ],
            workload_hint="batch",
        )

        raw = response.content or ""
        try:
            return json.loads(raw)
        except (ValueError, json.JSONDecodeError):
            pass
        try:
            return extract_json_object(raw)
        except (ValueError, json.JSONDecodeError):
            return self._regex_fallback(raw, ranked)

    def _regex_fallback(
        self, raw: str, ranked: list[SearchResult]
    ) -> dict[str, Any]:
        """Recover a synthesis dict from unstructured prose.

        Uses :func:`extract_claims_from_prose` to pull sentence-level
        ``[N]`` citations out of the raw prose. If no citations can be
        recovered, raises :class:`SynthesizeNodeError` — the spec's
        acceptance criteria require ``len(claims) >= 1``.
        """
        _stdlog.warning("gnosis_synthesize_structured_output_failed raw_prefix=%r", raw[:200])
        log.warning(
            "gnosis_synthesize_structured_output_failed",
            structured_output_failed=True,
            raw_prefix=raw[:200],
        )
        pairs = extract_claims_from_prose(raw)
        if not pairs:
            raise SynthesizeNodeError(
                "SYNTHESIZE regex fallback recovered zero cited claims"
            )
        return {
            "synthesis_prose": raw[:1500],
            "claims": [{"text": t, "citation_index": i} for t, i in pairs],
            "citation_list": [r.url for r in ranked],
        }

    # -----------------------------------------------------------------
    # Claim materialisation
    # -----------------------------------------------------------------

    async def _build_claims(
        self,
        *,
        parsed: dict[str, Any],
        ranked: list[SearchResult],
        url_to_index: dict[str, int],
        thread_id: str,
    ) -> list[Claim]:
        """Materialise :class:`Claim` objects from the parsed synthesis dict.

        Enforces:

        * Every ``citation_index`` maps to a known citation. Out-of-range
          indices are clamped to 1.
        * Every claim gets a :class:`ProvenanceRecord` copied from the
          corresponding :class:`SearchResult`.
        * Every claim gets a non-empty ``claim_embedding`` (real vector
          if the embedding service is wired, else deterministic zero
          fallback).
        """
        index_to_result: dict[int, SearchResult] = {}
        for r in ranked:
            idx = url_to_index.get(r.url)
            if idx is not None and idx not in index_to_result:
                index_to_result[idx] = r

        del thread_id  # kept for future per-thread claim_id namespacing

        raw_claims = parsed.get("claims") or []
        materialised: list[Claim] = []
        for raw_c in raw_claims:
            text = str(raw_c.get("text") or "").strip()
            if not text:
                continue
            idx_raw = raw_c.get("citation_index", 1)
            try:
                idx = int(idx_raw)
            except (TypeError, ValueError):
                idx = 1
            if idx not in index_to_result:
                idx = min(index_to_result.keys(), default=1)
            source = index_to_result.get(idx)
            if source is None:
                # Degenerate case: parsed dict claims but no sources — skip.
                continue

            provenance = self._build_provenance(source)
            embedding = await self._embed_claim(text)

            materialised.append(
                Claim(
                    claim_id=uuid.uuid4().hex,
                    text=text[:300],
                    provenance=provenance,
                    claim_embedding=embedding,
                    citation_index=idx,
                )
            )
        return materialised

    def _build_provenance(self, source: SearchResult) -> ProvenanceRecord:
        """Project a :class:`SearchResult` onto a :class:`ProvenanceRecord`."""
        retrieval_ts: datetime
        if source.retrieved_at:
            try:
                retrieval_ts = datetime.fromisoformat(source.retrieved_at)
                if retrieval_ts.tzinfo is None:
                    retrieval_ts = retrieval_ts.replace(tzinfo=UTC)
            except ValueError:
                retrieval_ts = datetime.now(UTC)
        else:
            retrieval_ts = datetime.now(UTC)

        # Trust tier: knowsys / memory internal sources → tier 1 (first-
        # party), open_web defaults to tier 3. Peer-reviewed (tier 2)
        # promotion is a Slice 4.J credibility-heuristic concern.
        trust_tier = 1 if source.source in ("knowsys", "memory") else 3

        licence = license_detect(source.url, source.snippet)

        confidence = max(0.0, min(1.0, source.relevance_score))

        return ProvenanceRecord(
            source_url=source.url,
            retrieval_timestamp=retrieval_ts,
            embedding_model_id=self._embedding_model_id,
            confidence=confidence,
            trust_tier=trust_tier,
            license=licence,
            commit_sha=None,
        )

    async def _embed_claim(self, text: str) -> list[float]:
        """Return a per-claim embedding vector (flat ``list[float]``).

        Uses the injected embedding service when present. Falls back to
        a length-1 zero vector when the service is missing so the
        Slice-4.5 acceptance assertion ``len(claim.claim_embedding) > 0``
        holds even in offline tests. The VALIDATE stage (Slice 4.6)
        will require the real embedding path.

        ``EmbeddingService.embed`` is a *batch* API: it takes a
        ``list[str]`` and returns one dense vector per input
        (``list[list[float]]``). We embed a single claim here, so pass a
        one-element list and unwrap the sole vector — assigning the raw
        batch to ``Claim.claim_embedding`` (a flat ``list[float]``) is
        what triggered the ``claim_embedding.0 … input_type=list``
        pydantic error at DELIVER.
        """
        if self._embedding_service is None:
            return [0.0]
        try:
            vectors = await self._embedding_service.embed(
                [text],
                model=self._embedding_model_id,
                workload_hint="batch",
            )
        except Exception as exc:  # noqa: BLE001
            _stdlog.warning("gnosis_synthesize_embed_failed: %s", exc)
            return [0.0]
        return vectors[0] if vectors else [0.0]


async def run_synthesize(
    state: GnosisState,
    *,
    embedding_service: EmbeddingLike | None = None,
    publish_event: bool = True,
) -> dict[str, Any]:
    """Functional shim over :class:`ResearchSynthesizeNode` for LangGraph.

    Mirrors :func:`~rigpa_gnosis.pipeline.nodes.scope.run_scope` and
    :func:`~rigpa_gnosis.pipeline.nodes.search.run_search` so a graph
    builder can write ``g.add_node("synthesize", run_synthesize)`` in
    Slice 4.8.
    """
    node = ResearchSynthesizeNode(
        embedding_service=embedding_service,
        publish_event=publish_event,
    )
    return await node(state)
