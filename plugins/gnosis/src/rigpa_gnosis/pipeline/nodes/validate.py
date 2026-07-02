"""VALIDATE stage node (Slice 4.6).

Consumes the :class:`~rigpa_gnosis.pipeline.schemas.SynthesisOutput`
produced by SYNTHESIZE (Slice 4.5) and enforces the ADR-030 95%
confidence gate:

* **Cosine gate.** For each claim, compare the pre-computed
  ``claim.claim_embedding`` against the embeddings of its cited
  evidence snippets (looked up in ``state.all_sources`` via
  ``citation_index``). Anything below the configured threshold
  (default 0.65, env
  ``RIGPA_PLUGIN_GNOSIS_VALIDATE_COSINE_THRESHOLD``) is flagged for
  corroboration.
* **Multi-source corroboration.** Independent-domain count parsed via
  :func:`urllib.parse.urlparse` on every ``ProvenanceRecord.source_url``
  in the synthesis (not just the claim's own citation). Two or more
  distinct domains lift the claim past the cosine check even when
  cosine < threshold. Internal ``knowsys://`` / ``memory://`` URIs
  count as their own pseudo-domain.
* **Contradiction check.** Re-embed ``"This is false: " + claim.text``
  via the injected :class:`EmbeddingLike` and cosine against the
  original ``claim_embedding``. Values > 0.85 mark the synthesis as
  internally incoherent.

**5% gate.** Aggregate ``failed_claims / total_claims``. Fails when
strictly greater than ``0.05``. Below 20 total claims, the absolute
threshold drops to 1 failed claim (zero tolerance) per §4.F.

**Failure transition.** On gate failure the node returns a state
delta with ``failure_mode="confidence_gate_triggered"`` and
``current_stage="VALIDATE"`` — the graph runner (Slice 4.8) reads
``failure_mode`` and halts before CRITIQUE. On gate failure we also
emit :data:`~rigpa_gnosis.services.events.CONFIDENCE_DELTA_TOPIC`
with ``delta = -rejection_fraction``.

**D24 repayment (Slice 4.5).** Slice 4.5 permitted a zero-vector
fallback in ``_embed_claim`` when no embedding service was wired.
VALIDATE cannot cosine against a zero-norm vector, so this node
raises :class:`ValidateNodeError` as soon as any claim's
``claim_embedding`` is zero-norm. Callers must inject a real
:class:`EmbeddingLike` upstream.
"""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, Any, Protocol
from urllib.parse import urlparse

import structlog

from rigpa_gnosis.pipeline.schemas import (
    Claim,
    ClaimValidationResult,
    SearchResult,
    SynthesisOutput,
    ValidationReport,
)
from rigpa_gnosis.services.events import (
    publish_confidence_delta,
    publish_stage_complete,
)
from rigpa_gnosis.settings import GnosisSettings

if TYPE_CHECKING:
    from collections.abc import Iterable

    from rigpa_gnosis.pipeline.state import GnosisState

log = structlog.get_logger(__name__)
_stdlog = logging.getLogger(__name__)

__all__ = [
    "EmbeddingLike",
    "ResearchValidateNode",
    "ValidateNodeError",
    "run_validate",
    "FAILURE_MODE_CONFIDENCE_GATE",
]


#: Frozen ``failure_mode`` tag Slice 4.6 writes to ``GnosisState`` and
#: the ``gnosis.confidence.delta`` payload on gate failure. Kept as a
#: module constant so consumers (graph runner, tests) do not string-
#: repeat the literal.
FAILURE_MODE_CONFIDENCE_GATE: str = "confidence_gate_triggered"

#: Absolute-count threshold below which the 5% gate reduces to zero
#: tolerance (§4.F). If ``total_claims < _ZERO_TOLERANCE_MIN`` any
#: single failed claim fails the gate.
_ZERO_TOLERANCE_MIN: int = 20

#: The 5% fractional threshold. Strictly greater-than triggers failure.
_GATE_FRACTION: float = 0.05

#: Contradiction cosine threshold: cosine( claim, "This is false: "+claim )
#: greater than this value indicates internal incoherence (§4.F).
_CONTRADICTION_THRESHOLD: float = 0.85

#: Multi-source corroboration requires this many *independent* domains
#: (§4.F). Two is deliberate — it matches the ADR-030 dual-source
#: minimum without over-constraining short syntheses.
_MIN_CORROBORATING_DOMAINS: int = 2

#: Default embedding model id — matches Slice 4.5's synthesize node so
#: the negation embedding vector is drawn from the same distribution as
#: ``claim.claim_embedding``. Callers can override at construction
#: time.
_DEFAULT_EMBEDDING_MODEL_ID: str = "BAAI/bge-base-en-v1.5"


class ValidateNodeError(RuntimeError):
    """Raised when VALIDATE cannot compute a valid :class:`ValidationReport`.

    Distinct from a *failing* gate: a failing gate is a happy-path
    outcome that yields a report with ``gate_passed=False``. This
    exception fires only on structural preconditions (no synthesis,
    zero-norm embedding, etc.). The graph runner (Slice 4.8)
    translates this into ``FAILED`` with
    ``failure_mode="validate_precondition_failed"``.
    """


class EmbeddingLike(Protocol):
    """Minimal EmbeddingService surface used by VALIDATE.

    Mirrors :class:`~rigpa_gnosis.pipeline.nodes.synthesize.EmbeddingLike`
    so a single ``LocalEmbeddingService`` instance can be shared across
    stages. Only the dense ``embed(text, *, model, workload_hint)``
    method is required.
    """

    async def embed(
        self, text: str, *, model: str = ..., workload_hint: str = ...
    ) -> list[float]:
        ...  # pragma: no cover — Protocol declaration


# ---------------------------------------------------------------------------
# Helpers — pure functions kept out of the class for easy unit testing.
# ---------------------------------------------------------------------------


def _cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity for two equal-length numeric vectors.

    Pure Python — avoids a numpy dependency at import time. Returns
    ``0.0`` on shape mismatch (VALIDATE treats mismatched dims as
    unusable and lets the multi-source check decide). Never raises for
    zero-norm inputs — callers must guard against those upstream so
    the gate failure gets a proper ``rejection_reason``.
    """
    if len(a) != len(b) or not a:
        return 0.0
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b, strict=False):
        dot += x * y
        na += x * x
        nb += y * y
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return dot / math.sqrt(na * nb)


def _is_zero_norm(vec: Iterable[float]) -> bool:
    """Return ``True`` iff every component is exactly zero.

    Uses exact-zero rather than an epsilon because the Slice 4.5
    zero-vector fallback is deterministic (``[0.0]``), not the result
    of numerical drift.
    """
    return all(v == 0.0 for v in vec)


def _domain_of(url: str) -> str:
    """Return the eTLD+1-ish domain for corroboration counting.

    We deliberately avoid a public-suffix-list dependency: a naïve
    ``netloc`` (with ``www.`` stripped) is sufficient for the Slice
    4.6 acceptance criteria and matches how the SEARCH-stage credibility
    heuristic will bucket sources in Slice 4.J. Internal
    ``knowsys://`` / ``memory://`` URIs return their scheme so each
    counts as its own pseudo-domain.
    """
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme in ("knowsys", "memory"):
        return f"{parsed.scheme}://{parsed.netloc or parsed.path.split('/')[0]}"
    netloc = (parsed.netloc or "").lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    return netloc


class ResearchValidateNode:
    """LangGraph-compatible VALIDATE stage node.

    Instantiated once per graph invocation with an injected
    :class:`EmbeddingLike` (**required** — Slice 4.5's zero-vector
    fallback is not tolerated here; see D24). Tests can pass a
    deterministic fake; production wires
    :class:`~rigpa_gnosis.services.local_embedding.LocalEmbeddingService`.
    """

    def __init__(
        self,
        *,
        embedding_service: EmbeddingLike,
        settings: GnosisSettings | None = None,
        embedding_model_id: str = _DEFAULT_EMBEDDING_MODEL_ID,
        publish_event: bool = True,
    ) -> None:
        if embedding_service is None:  # type: ignore[unreachable]
            raise ValidateNodeError(
                "VALIDATE requires a real EmbeddingLike — Slice 4.5's "
                "zero-vector fallback is not tolerated (D24)."
            )
        self._embedding_service = embedding_service
        self._settings = settings or GnosisSettings()
        self._embedding_model_id = embedding_model_id
        self._publish_event = publish_event

    async def __call__(self, state: GnosisState) -> dict[str, Any]:
        """Run one VALIDATE pass and return the state delta."""
        thread_id: str = state.get("thread_id") or ""
        if not thread_id:
            raise ValidateNodeError("VALIDATE requires a thread_id on state")

        synthesis: SynthesisOutput | None = state.get("synthesis")
        if synthesis is None:
            raise ValidateNodeError(
                "VALIDATE received no SynthesisOutput — did SYNTHESIZE run?"
            )

        sources: list[SearchResult] = list(state.get("all_sources") or [])
        # url → SearchResult (first occurrence wins, matching Slice 4.5).
        url_to_source: dict[str, SearchResult] = {}
        for r in sources:
            url_to_source.setdefault(r.url, r)

        claim_results: list[ClaimValidationResult] = []
        for claim in synthesis.claims:
            claim_results.append(
                await self._validate_claim(
                    claim=claim,
                    synthesis=synthesis,
                    url_to_source=url_to_source,
                )
            )

        report = self._build_report(
            thread_id=thread_id, claim_results=claim_results
        )

        scope_hash = (
            state.get("scope").scope_hash if state.get("scope") else ""
        )

        # Emit the confidence-delta signal. Slice 4.6 emits on every
        # VALIDATE invocation so S3-Governance observes the pass path
        # too (delta == 0 on success).
        if self._publish_event:
            delta_value = (
                -report.rejection_fraction if not report.gate_passed else 0.0
            )
            await publish_confidence_delta(
                thread_id=thread_id,
                scope_hash=scope_hash,
                delta=delta_value,
                rejection_fraction=report.rejection_fraction,
                gate_passed=report.gate_passed,
                failure_mode=(
                    "" if report.gate_passed else FAILURE_MODE_CONFIDENCE_GATE
                ),
            )

        # On the happy path emit ``stage_complete`` too so downstream
        # per-stage consumers see VALIDATE. On failure we skip it —
        # only ``confidence.delta`` fires so the failure semantics stay
        # unambiguous (matches the §4.F spec: "halts before CRITIQUE").
        if self._publish_event and report.gate_passed:
            await publish_stage_complete(
                thread_id=thread_id,
                scope_hash=scope_hash,
                stage="VALIDATE",
                status="COMPLETE",
                result_count=report.total_claims,
            )

        log.info(
            "gnosis_validate_complete",
            thread_id=thread_id,
            total=report.total_claims,
            failed=report.failed_claims,
            rejection_fraction=round(report.rejection_fraction, 4),
            gate_passed=report.gate_passed,
        )

        delta: dict[str, Any] = {
            "validation": report,
            "current_stage": "VALIDATE",
        }
        if not report.gate_passed:
            delta["failure_mode"] = FAILURE_MODE_CONFIDENCE_GATE
        return delta

    # ------------------------------------------------------------------
    # Per-claim validation
    # ------------------------------------------------------------------

    async def _validate_claim(
        self,
        *,
        claim: Claim,
        synthesis: SynthesisOutput,
        url_to_source: dict[str, SearchResult],
    ) -> ClaimValidationResult:
        """Run all three checks for one claim; return a result row."""
        # D24 guard: refuse zero-norm claim embeddings. Raising here
        # (rather than marking the claim invalid) is deliberate — a
        # zero-norm embedding means SYNTHESIZE ran without an
        # embedding service, which is a *pipeline configuration* bug
        # not a *research* failure.
        if not claim.claim_embedding or _is_zero_norm(claim.claim_embedding):
            raise ValidateNodeError(
                f"claim {claim.claim_id!r} has zero-norm embedding — "
                "SYNTHESIZE must be wired with a real EmbeddingLike (D24)."
            )

        # ---- (1) claim-vs-evidence cosine ------------------------------
        cosine_similarity, evidence_source = await self._best_evidence_cosine(
            claim=claim,
            synthesis=synthesis,
            url_to_source=url_to_source,
        )

        # ---- (2) multi-source corroboration -----------------------------
        corroborating_domains = await self._count_corroborating_domains(
            claim=claim,
            synthesis=synthesis,
            url_to_source=url_to_source,
        )

        # ---- (3) contradiction ------------------------------------------
        contradiction_score = await self._contradiction_score(claim)

        # ---- Decision ---------------------------------------------------
        threshold = self._settings.validate_cosine_threshold

        rejection_reason: str | None = None
        validated = True

        if contradiction_score > _CONTRADICTION_THRESHOLD:
            validated = False
            rejection_reason = (
                f"contradiction score {contradiction_score:.3f} > "
                f"{_CONTRADICTION_THRESHOLD}"
            )
        elif cosine_similarity < threshold:
            # Cosine is weak — corroboration is the only lift.
            if corroborating_domains < _MIN_CORROBORATING_DOMAINS:
                validated = False
                rejection_reason = (
                    f"cosine {cosine_similarity:.3f} < {threshold} and only "
                    f"{corroborating_domains} independent domain(s) "
                    f"(need {_MIN_CORROBORATING_DOMAINS})"
                )

        del evidence_source  # kept for future logging / debug hooks
        return ClaimValidationResult(
            claim_id=claim.claim_id,
            cosine_similarity=cosine_similarity,
            corroborating_sources=corroborating_domains,
            contradiction_score=contradiction_score,
            validated=validated,
            rejection_reason=rejection_reason,
        )

    async def _best_evidence_cosine(
        self,
        *,
        claim: Claim,
        synthesis: SynthesisOutput,
        url_to_source: dict[str, SearchResult],
    ) -> tuple[float, SearchResult | None]:
        """Return (best cosine, source) between claim and its cited evidence.

        Uses ``claim.citation_index`` to look up the cited URL in
        ``synthesis.citation_list``, then ``url_to_source`` to find the
        underlying :class:`SearchResult`. Prefers
        ``SearchResult.raw_embedding`` when present (SEARCH-stage
        pre-embedded snippet, cheaper); falls back to re-embedding the
        snippet via the injected :class:`EmbeddingLike`.

        Returns ``(0.0, None)`` if the citation cannot be resolved —
        the caller treats a zero cosine as "unable to verify" and
        depends on the multi-source check to lift.
        """
        idx = claim.citation_index
        if not synthesis.citation_list or idx < 1 or idx > len(
            synthesis.citation_list
        ):
            return 0.0, None
        cited_url = synthesis.citation_list[idx - 1]
        source = url_to_source.get(cited_url)
        if source is None:
            return 0.0, None

        evidence_vec: list[float]
        if source.raw_embedding and not _is_zero_norm(source.raw_embedding):
            evidence_vec = list(source.raw_embedding)
        else:
            try:
                evidence_vec = await self._embedding_service.embed(
                    source.snippet or source.title or cited_url,
                    model=self._embedding_model_id,
                    workload_hint="batch",
                )
            except Exception as exc:  # noqa: BLE001
                _stdlog.warning(
                    "gnosis_validate_evidence_embed_failed: %s", exc
                )
                return 0.0, source

        if _is_zero_norm(evidence_vec):
            return 0.0, source

        return _cosine(claim.claim_embedding, evidence_vec), source

    async def _count_corroborating_domains(
        self,
        *,
        claim: Claim,
        synthesis: SynthesisOutput,
        url_to_source: dict[str, SearchResult],
    ) -> int:
        """Count *supporting* independent domains for one claim.

        §4.F requires "multi-source corroboration — at least two
        independent source URLs must support the claim". Slice 4.6
        operationalises "support" as ``cosine(claim, source_embedding)
        ≥ threshold``: a source only *counts* toward corroboration if
        it independently agrees with the claim's semantic content. This
        is deliberately stricter than "all citations on the synthesis"
        — an off-topic citation would otherwise lift every failing
        claim into passing.

        The claim's *own* primary citation contributes at most one
        domain to the count so a claim only cited by a single source
        can never satisfy the multi-source rule on its own — exactly
        the property the ADR-030 gate exists to enforce.
        """
        threshold = self._settings.validate_cosine_threshold
        supporting_domains: set[str] = set()
        for url in synthesis.citation_list:
            if not url:
                continue
            source = url_to_source.get(url)
            if source is None:
                continue
            evidence_vec: list[float]
            if source.raw_embedding and not _is_zero_norm(source.raw_embedding):
                evidence_vec = list(source.raw_embedding)
            else:
                try:
                    evidence_vec = await self._embedding_service.embed(
                        source.snippet or source.title or url,
                        model=self._embedding_model_id,
                        workload_hint="batch",
                    )
                except Exception as exc:  # noqa: BLE001
                    _stdlog.warning(
                        "gnosis_validate_corroboration_embed_failed: %s", exc
                    )
                    continue
            if _is_zero_norm(evidence_vec):
                continue
            if _cosine(claim.claim_embedding, evidence_vec) >= threshold:
                supporting_domains.add(_domain_of(url))
        return len(supporting_domains)

    async def _contradiction_score(self, claim: Claim) -> float:
        """Cosine between ``claim`` and its own negation-framed re-embedding.

        Values > :data:`_CONTRADICTION_THRESHOLD` mark the claim as
        internally incoherent. We swallow embed errors and return
        ``0.0`` (no evidence of contradiction) so a transient embed
        failure does not spuriously fail the gate.
        """
        try:
            neg_vec = await self._embedding_service.embed(
                f"This is false: {claim.text}",
                model=self._embedding_model_id,
                workload_hint="batch",
            )
        except Exception as exc:  # noqa: BLE001
            _stdlog.warning("gnosis_validate_negation_embed_failed: %s", exc)
            return 0.0
        if not neg_vec or _is_zero_norm(neg_vec):
            return 0.0
        return _cosine(claim.claim_embedding, neg_vec)

    # ------------------------------------------------------------------
    # Gate arithmetic
    # ------------------------------------------------------------------

    def _build_report(
        self, *, thread_id: str, claim_results: list[ClaimValidationResult]
    ) -> ValidationReport:
        """Aggregate per-claim results into a :class:`ValidationReport`."""
        total = len(claim_results)
        failed = sum(1 for r in claim_results if not r.validated)
        rejection_fraction = (failed / total) if total > 0 else 0.0

        # §4.F 5% gate with zero-tolerance floor below 20 claims.
        if total == 0:
            gate_passed = True
        elif total < _ZERO_TOLERANCE_MIN:
            gate_passed = failed == 0
        else:
            gate_passed = rejection_fraction <= _GATE_FRACTION

        return ValidationReport(
            thread_id=thread_id,
            total_claims=total,
            failed_claims=failed,
            rejection_fraction=rejection_fraction,
            gate_passed=gate_passed,
            claim_results=claim_results,
        )


async def run_validate(
    state: GnosisState,
    *,
    embedding_service: EmbeddingLike,
    settings: GnosisSettings | None = None,
    publish_event: bool = True,
) -> dict[str, Any]:
    """Functional shim over :class:`ResearchValidateNode` for LangGraph.

    Mirrors :func:`~rigpa_gnosis.pipeline.nodes.synthesize.run_synthesize`
    so a graph builder can write ``g.add_node("validate", run_validate)``
    in Slice 4.8.
    """
    node = ResearchValidateNode(
        embedding_service=embedding_service,
        settings=settings,
        publish_event=publish_event,
    )
    return await node(state)
