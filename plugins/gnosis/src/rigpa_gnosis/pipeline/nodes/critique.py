"""CRITIQUE stage node (Slice 4.7).

Consumes ``state["synthesis"]`` + ``state["validation"]`` produced by
SYNTHESIZE (Slice 4.5) and VALIDATE (Slice 4.6), runs a single
adversarial-review LLM call, and emits a
:class:`~rigpa_gnosis.pipeline.schemas.CritiqueReport`.

Per §4.G the CRITIQUE stage:

* Combines two prompt fragments (reflection + adversarial) into one
  system message and issues **one** LLM call per synthesis \u2014 the
  ``epistemic_budget`` cap forbids per-claim calls.
* Recovers a ``critique_notes`` matrix (one entry per claim) via the
  same two-stage recovery used in SYNTHESIZE: ``json.loads`` \u2192
  :func:`extract_json_object` \u2192 conservative fallback (mark every
  claim ``accept`` with ``challenge_strength=0.0``).
* Optionally attaches a ``humility_caveat`` when the LLM sets
  ``humility_warranted=true`` **and** the injected
  :class:`~rigpa_gnosis.services.logos_query.LOGOSQueryService` returns
  non-empty text for ``research.epistemic_humility``.
* **Re-evaluates the 5% gate** after demoting any previously-validated
  claim whose recommendation is ``reject``. On post-critique failure
  the node returns ``failure_mode="critique_escalation"`` \u2014 the
  graph runner (Slice 4.8) halts before DELIVER.

Slice 4.7 does not persist the ``CritiqueReport`` (D25-style deferral;
DELIVER lands persistence in Slice 4.8). It emits exactly one
``gnosis.research.stage_complete`` envelope on the happy path and one
``gnosis.confidence.delta`` envelope when the post-critique gate fails.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any, Protocol

import structlog
from rigpa.core.llm import LLMMessage, get_gateway

from rigpa_gnosis.pipeline.nodes.validate import (
    _GATE_FRACTION,
    _ZERO_TOLERANCE_MIN,
)
from rigpa_gnosis.pipeline.prompts.adversarial import (
    ADVERSARIAL_SYSTEM_FRAGMENT,
    USER_PROMPT_TEMPLATE,
    format_claim_line,
)
from rigpa_gnosis.pipeline.prompts.reflection import REFLECTION_SYSTEM_FRAGMENT
from rigpa_gnosis.pipeline.schemas import (
    Claim,
    ClaimValidationResult,
    CritiqueNote,
    CritiqueRecommendation,
    CritiqueReport,
    SynthesisOutput,
    ValidationReport,
)
from rigpa_gnosis.pipeline.utils.parsing import extract_json_object
from rigpa_gnosis.services.events import (
    publish_confidence_delta,
    publish_stage_complete,
)
from rigpa_gnosis.services.logos_query import LOGOSQueryService, UnknownAxiomError

if TYPE_CHECKING:
    from rigpa_gnosis.pipeline.state import GnosisState

log = structlog.get_logger(__name__)
_stdlog = logging.getLogger(__name__)

__all__ = [
    "CritiqueNodeError",
    "FAILURE_MODE_CRITIQUE_ESCALATION",
    "LOGOSLike",
    "ResearchCritiqueNode",
    "run_critique",
]


#: Frozen ``failure_mode`` tag emitted when post-critique gate fails.
#: Distinct from VALIDATE's ``confidence_gate_triggered`` so consumers
#: can tell *why* the pipeline halted.
FAILURE_MODE_CRITIQUE_ESCALATION: str = "critique_escalation"

#: LOGOS key CRITIQUE looks up to decide whether to attach a humility
#: caveat. Slice 4.7 registered this in
#: :mod:`rigpa.protocols.axioms.research`.
_HUMILITY_AXIOM_KEY: str = "research.epistemic_humility"

#: Frozen recommendation vocabulary. Values outside this set are
#: coerced to ``"accept"`` with a warning.
_VALID_RECOMMENDATIONS: frozenset[str] = frozenset(
    {"accept", "weaken", "reject"}
)


class CritiqueNodeError(RuntimeError):
    """Raised when CRITIQUE cannot produce a valid :class:`CritiqueReport`.

    The graph runner (Slice 4.8) translates this into ``FAILED`` with
    ``failure_mode="critique_precondition_failed"`` \u2014 distinct from
    ``critique_escalation`` (which is a *research* failure, not a
    *pipeline* failure).
    """


class LOGOSLike(Protocol):
    """Minimal :class:`LOGOSQueryService` surface used by CRITIQUE.

    Kept as a ``Protocol`` so tests can inject a lightweight fake
    without importing the real service. ``query_axiom`` may raise
    :class:`UnknownAxiomError` when the key is not registered; CRITIQUE
    treats that as "no caveat needed".
    """

    def query_axiom(self, key: str) -> str:
        ...  # pragma: no cover — Protocol declaration


class ResearchCritiqueNode:
    """LangGraph-compatible CRITIQUE stage node.

    Instantiated once per graph invocation with an optional injected
    :class:`LOGOSLike` (defaults to :class:`LOGOSQueryService`). Tests
    can pass a deterministic fake; production wires the real service
    from :meth:`GnosisPlugin.startup`.
    """

    def __init__(
        self,
        *,
        logos: LOGOSLike | None = None,
        publish_event: bool = True,
    ) -> None:
        self._logos = logos or LOGOSQueryService()
        self._publish_event = publish_event

    async def __call__(self, state: GnosisState) -> dict[str, Any]:
        """Run one CRITIQUE pass and return the state delta."""
        thread_id: str = state.get("thread_id") or ""
        if not thread_id:
            raise CritiqueNodeError("CRITIQUE requires a thread_id on state")

        synthesis: SynthesisOutput | None = state.get("synthesis")
        if synthesis is None:
            raise CritiqueNodeError(
                "CRITIQUE received no SynthesisOutput — did SYNTHESIZE run?"
            )
        validation: ValidationReport | None = state.get("validation")
        if validation is None:
            raise CritiqueNodeError(
                "CRITIQUE received no ValidationReport — did VALIDATE run?"
            )

        # ---- LLM adversarial pass ------------------------------------
        try:
            parsed = await self._critique_via_gateway(
                synthesis=synthesis, scope=state.get("scope")
            )
        except CritiqueNodeError:
            raise
        except Exception as exc:  # noqa: BLE001 — gateway path is unpredictable
            _stdlog.warning("critique_gateway_error: %s", exc)
            raise CritiqueNodeError(f"CRITIQUE gateway call failed: {exc}") from exc

        notes = self._materialise_notes(
            parsed=parsed, claims=synthesis.claims
        )

        # ---- Post-critique gate re-evaluation ------------------------
        rejected_ids = {
            n.claim_id for n in notes if n.recommendation == "reject"
        }
        demoted_validation = self._demote_rejected(
            validation=validation, rejected_ids=rejected_ids
        )
        post_gate_passed = self._recompute_gate(demoted_validation)

        # ---- Humility caveat -----------------------------------------
        humility_warranted = bool(parsed.get("humility_warranted"))
        humility_caveat = (
            self._humility_text() if humility_warranted else None
        )

        report = CritiqueReport(
            thread_id=thread_id,
            critique_notes=notes,
            humility_caveat=humility_caveat,
            post_critique_gate_passed=post_gate_passed,
        )

        scope_hash = (
            state.get("scope").scope_hash if state.get("scope") else ""
        )

        # ---- Events --------------------------------------------------
        if self._publish_event and not post_gate_passed:
            # Emit confidence.delta with the new (demoted) rejection
            # fraction so S3-Governance sees a signed drop from
            # VALIDATE's baseline.
            await publish_confidence_delta(
                thread_id=thread_id,
                scope_hash=scope_hash,
                delta=-demoted_validation.rejection_fraction,
                rejection_fraction=demoted_validation.rejection_fraction,
                gate_passed=False,
                failure_mode=FAILURE_MODE_CRITIQUE_ESCALATION,
            )
        if self._publish_event and post_gate_passed:
            await publish_stage_complete(
                thread_id=thread_id,
                scope_hash=scope_hash,
                stage="CRITIQUE",
                status="COMPLETE",
                result_count=len(notes),
            )

        log.info(
            "gnosis_critique_complete",
            thread_id=thread_id,
            n_notes=len(notes),
            rejected=len(rejected_ids),
            post_gate_passed=post_gate_passed,
            humility=humility_caveat is not None,
        )

        delta: dict[str, Any] = {
            "critique": report,
            "current_stage": "CRITIQUE",
        }
        # Optionally update the validation report on state so
        # DELIVER (Slice 4.8) sees the demoted matrix.
        if rejected_ids:
            delta["validation"] = demoted_validation
        if not post_gate_passed:
            delta["failure_mode"] = FAILURE_MODE_CRITIQUE_ESCALATION
        return delta

    # ------------------------------------------------------------------
    # Gateway + parsing
    # ------------------------------------------------------------------

    async def _critique_via_gateway(
        self, *, synthesis: SynthesisOutput, scope: Any
    ) -> dict[str, Any]:
        """Call the LLM gateway once and return a parsed dict.

        Two-stage recovery mirrors SYNTHESIZE:

        1. ``json.loads(response.content)`` \u2014 happy path.
        2. :func:`extract_json_object` \u2014 recovers first ``{ ... }``.

        On both failures, returns a conservative fallback dict where
        every claim recommendation is ``accept`` and
        ``humility_warranted=False``. This keeps the pipeline moving
        forward on a bad LLM day \u2014 the ADR-030 gate already ran at
        VALIDATE, so a permissive CRITIQUE default only *skips*
        additional scrutiny.
        """
        refined_query = getattr(scope, "refined_query", "")
        claims_block = "\n".join(
            format_claim_line(c.claim_id, c.text, c.citation_index)
            for c in synthesis.claims
        )
        user_msg = USER_PROMPT_TEMPLATE.format(
            refined_query=refined_query,
            synthesis_prose=synthesis.synthesis_prose or "",
            n_claims=len(synthesis.claims),
            claims_block=claims_block,
        )
        system_msg = (
            REFLECTION_SYSTEM_FRAGMENT + "\n\n" + ADVERSARIAL_SYSTEM_FRAGMENT
        )
        gateway = get_gateway()
        response = await gateway.chat(
            [
                LLMMessage(role="system", content=system_msg),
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
            _stdlog.warning(
                "gnosis_critique_structured_output_failed raw_prefix=%r",
                raw[:200],
            )
            log.warning(
                "gnosis_critique_structured_output_failed",
                structured_output_failed=True,
                raw_prefix=raw[:200],
            )
            return {"critique_notes": [], "humility_warranted": False}

    # ------------------------------------------------------------------
    # Note materialisation
    # ------------------------------------------------------------------

    def _materialise_notes(
        self, *, parsed: dict[str, Any], claims: list[Claim]
    ) -> list[CritiqueNote]:
        """Build one :class:`CritiqueNote` per input claim.

        The LLM may omit claims, invent extra ``claim_id`` values, or
        return unknown ``recommendation`` strings \u2014 we defensively
        normalise all three: missing claims become ``accept`` /
        ``challenge_strength=0.0``; extra ids are dropped; unknown
        recommendations become ``accept`` with a warning.
        """
        raw_notes = parsed.get("critique_notes") or []
        by_id: dict[str, dict[str, Any]] = {}
        for entry in raw_notes:
            if not isinstance(entry, dict):
                continue
            cid = str(entry.get("claim_id") or "").strip()
            if cid:
                by_id[cid] = entry

        out: list[CritiqueNote] = []
        for claim in claims:
            raw = by_id.get(claim.claim_id) or {}
            rec_raw = str(raw.get("recommendation") or "accept").lower().strip()
            if rec_raw not in _VALID_RECOMMENDATIONS:
                _stdlog.warning(
                    "gnosis_critique_unknown_recommendation cid=%s rec=%r",
                    claim.claim_id,
                    rec_raw,
                )
                rec_raw = "accept"
            recommendation: CritiqueRecommendation = rec_raw  # type: ignore[assignment]

            try:
                strength = float(raw.get("challenge_strength", 0.0))
            except (TypeError, ValueError):
                strength = 0.0
            strength = max(0.0, min(1.0, strength))

            counter = str(raw.get("counter_argument") or "").strip()[:2000]

            out.append(
                CritiqueNote(
                    claim_id=claim.claim_id,
                    challenge_strength=strength,
                    counter_argument=counter,
                    recommendation=recommendation,
                )
            )
        return out

    # ------------------------------------------------------------------
    # Gate re-evaluation
    # ------------------------------------------------------------------

    def _demote_rejected(
        self,
        *,
        validation: ValidationReport,
        rejected_ids: set[str],
    ) -> ValidationReport:
        """Return a new :class:`ValidationReport` with rejected claims flipped.

        Only claims that were previously ``validated=True`` get flipped
        \u2014 an already-failed claim cannot double-fail. The returned
        report keeps the original ``claim_results`` order so DELIVER's
        table-style rendering stays stable across the demotion.
        """
        if not rejected_ids:
            return validation

        demoted: list[ClaimValidationResult] = []
        for cr in validation.claim_results:
            if cr.claim_id in rejected_ids and cr.validated:
                demoted.append(
                    ClaimValidationResult(
                        claim_id=cr.claim_id,
                        cosine_similarity=cr.cosine_similarity,
                        corroborating_sources=cr.corroborating_sources,
                        contradiction_score=cr.contradiction_score,
                        validated=False,
                        rejection_reason=(
                            cr.rejection_reason
                            or "CRITIQUE recommendation=reject"
                        ),
                    )
                )
            else:
                demoted.append(cr)

        failed = sum(1 for r in demoted if not r.validated)
        total = len(demoted)
        rej_frac = (failed / total) if total > 0 else 0.0
        return ValidationReport(
            thread_id=validation.thread_id,
            total_claims=total,
            failed_claims=failed,
            rejection_fraction=rej_frac,
            gate_passed=self._gate_pass(total=total, failed=failed),
            claim_results=demoted,
        )

    def _recompute_gate(self, validation: ValidationReport) -> bool:
        """Read the (post-demotion) ``gate_passed`` flag."""
        return validation.gate_passed

    @staticmethod
    def _gate_pass(*, total: int, failed: int) -> bool:
        """5%-gate arithmetic identical to VALIDATE (Slice 4.6)."""
        if total == 0:
            return True
        if total < _ZERO_TOLERANCE_MIN:
            return failed == 0
        return (failed / total) <= _GATE_FRACTION

    # ------------------------------------------------------------------
    # Humility lookup
    # ------------------------------------------------------------------

    def _humility_text(self) -> str | None:
        """Return the LOGOS-registered humility caveat text or ``None``.

        Slice 4.7 inlines the axiom text verbatim; Slice 4.9's real
        LOGOS service will template it with per-thread context.
        """
        try:
            text = self._logos.query_axiom(_HUMILITY_AXIOM_KEY)
        except UnknownAxiomError:
            return None
        return text or None


async def run_critique(
    state: GnosisState,
    *,
    logos: LOGOSLike | None = None,
    publish_event: bool = True,
) -> dict[str, Any]:
    """Functional shim over :class:`ResearchCritiqueNode` for LangGraph.

    Mirrors :func:`run_synthesize` / :func:`run_validate` so a graph
    builder can write ``g.add_node("critique", run_critique)`` in
    Slice 4.8.
    """
    node = ResearchCritiqueNode(logos=logos, publish_event=publish_event)
    return await node(state)
