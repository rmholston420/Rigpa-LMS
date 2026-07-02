"""ARGUE stage — claim→claim argument-graph extraction (Slice C.3; Layer 3).

Runs *after* DELIVER has assembled the final :class:`ResearchReport`, so
it operates on the FINAL claim set only. It asks the LLM gateway to
identify directed relationships among those claims and attaches the
resulting edge list to ``report.claim_edges``.

Design mirrors the CRITIQUE stage (Slice 4.7):

* **One LLM call** via the shared :func:`rigpa.core.llm.get_gateway`
  seam (``workload_hint="batch"``) — no bespoke client.
* **Two-stage JSON recovery**: ``json.loads`` → :func:`extract_json_object`
  → conservative fallback (empty edge list).
* **Graceful degradation** (mirrors CRITIQUE / Layer-2): on gateway
  failure, malformed output, timeout, or the feature flag being off, the
  node LOGS a warning and returns an EMPTY edge list. The run always
  completes — ARGUE never raises, so the pipeline never 5xxs because of
  the argument graph.
* **Feature-flag gate**: extraction only runs when
  ``settings.phase_4_live_model`` is truthy (the same gate that guards
  the live-model paths). When the flag is off or ``settings`` is absent,
  ARGUE returns an empty edge list without calling the gateway.

Defensive edge hygiene:

* Edges whose ``source_claim_id`` / ``target_claim_id`` are not in the
  final claim set are DROPPED (dangling-edge guard).
* Self-edges (source == target) are dropped.
* Unknown ``relation`` values are dropped.
* Duplicate (source, target, relation) triples are de-duplicated.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

from rigpa.core.llm import LLMMessage, get_gateway

from rigpa_gnosis.pipeline.prompts.argument_graph import (
    ARGUMENT_GRAPH_SYSTEM_FRAGMENT,
    USER_PROMPT_TEMPLATE,
    format_claim_line,
)
from rigpa_gnosis.pipeline.schemas import ClaimEdge
from rigpa_gnosis.pipeline.utils.parsing import extract_json_object

if TYPE_CHECKING:
    from rigpa_gnosis.pipeline.schemas import Claim, ResearchReport
    from rigpa_gnosis.pipeline.state import GnosisState

log = logging.getLogger(__name__)

__all__ = ["ResearchArgueNode", "run_argue"]

#: Frozen relation vocabulary. Values outside this set are dropped.
_VALID_RELATIONS: frozenset[str] = frozenset(
    {"supports", "contradicts", "refines"}
)


class ResearchArgueNode:
    """LangGraph-compatible ARGUE stage node (Slice C.3).

    Instantiated once per graph invocation. ``settings`` gates the
    extraction (``phase_4_live_model``); ``publish_event`` is accepted
    for signature parity with the other stage nodes (ARGUE emits no
    events of its own in this slice).
    """

    def __init__(
        self,
        *,
        settings: Any = None,
        publish_event: bool = True,
    ) -> None:
        self._settings = settings
        self._publish_event = publish_event

    async def __call__(self, state: GnosisState) -> dict[str, Any]:
        """Run one ARGUE pass and return the state delta.

        Never raises: any failure degrades to an empty edge list so the
        pipeline terminus stays clean.
        """
        report: ResearchReport | None = state.get("final")
        if report is None:
            # DELIVER did not run (or ran degraded). Nothing to annotate.
            log.warning("gnosis.argue.no_final_report")
            return {"current_stage": "ARGUE"}

        claims = list(report.claims)
        edges = await self._extract_edges(claims)
        report.claim_edges = edges

        log.info(
            "gnosis.argue.complete",
            extra={
                "thread_id": report.thread_id,
                "n_claims": len(claims),
                "n_edges": len(edges),
            },
        )
        return {"final": report, "current_stage": "ARGUE"}

    async def _extract_edges(self, claims: list[Claim]) -> list[ClaimEdge]:
        """Extract claim→claim edges, degrading gracefully to ``[]``.

        Returns an empty list when the feature flag is off, when there
        are fewer than two claims, on any gateway error, or on malformed
        output.
        """
        if not getattr(self._settings, "phase_4_live_model", False):
            log.info("gnosis.argue.skipped_disabled")
            return []
        if len(claims) < 2:
            log.info("gnosis.argue.skipped_insufficient_claims")
            return []

        try:
            parsed = await self._argue_via_gateway(claims)
        except Exception as exc:  # noqa: BLE001 — gateway path is unpredictable
            log.warning("gnosis.argue.gateway_error: %s", exc)
            return []

        return self._materialise_edges(parsed=parsed, claims=claims)

    async def _argue_via_gateway(
        self, claims: list[Claim]
    ) -> dict[str, Any]:
        """Call the LLM gateway once and return a parsed dict.

        Two-stage recovery mirrors CRITIQUE: ``json.loads`` →
        :func:`extract_json_object` → ``{"edges": []}``.
        """
        claims_block = "\n".join(
            format_claim_line(c.claim_id, c.text) for c in claims
        )
        user_msg = USER_PROMPT_TEMPLATE.format(
            n_claims=len(claims),
            claims_block=claims_block,
        )
        gateway = get_gateway()
        response = await gateway.chat(
            [
                LLMMessage(
                    role="system", content=ARGUMENT_GRAPH_SYSTEM_FRAGMENT
                ),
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
            log.warning(
                "gnosis.argue.structured_output_failed raw_prefix=%r",
                raw[:200],
            )
            return {"edges": []}

    def _materialise_edges(
        self, *, parsed: dict[str, Any], claims: list[Claim]
    ) -> list[ClaimEdge]:
        """Build a clean :class:`ClaimEdge` list from a parsed dict.

        Drops dangling endpoints (ids not in the claim set), self-edges,
        unknown relations, and duplicate triples. Never raises: a
        malformed entry is skipped, not fatal.
        """
        valid_ids = {c.claim_id for c in claims}
        raw_edges = parsed.get("edges")
        if not isinstance(raw_edges, list):
            return []

        seen: set[tuple[str, str, str]] = set()
        out: list[ClaimEdge] = []
        for entry in raw_edges:
            if not isinstance(entry, dict):
                continue
            source = str(entry.get("source_claim_id") or "").strip()
            target = str(entry.get("target_claim_id") or "").strip()
            relation = str(entry.get("relation") or "").lower().strip()

            if source not in valid_ids or target not in valid_ids:
                log.debug(
                    "gnosis.argue.dropped_dangling_edge src=%r tgt=%r",
                    source,
                    target,
                )
                continue
            if source == target:
                continue
            if relation not in _VALID_RELATIONS:
                log.debug("gnosis.argue.dropped_unknown_relation rel=%r", relation)
                continue

            key = (source, target, relation)
            if key in seen:
                continue
            seen.add(key)

            rationale_raw = entry.get("rationale")
            rationale = (
                str(rationale_raw).strip()[:500]
                if rationale_raw not in (None, "")
                else None
            )

            out.append(
                ClaimEdge(
                    source_claim_id=source,
                    target_claim_id=target,
                    relation=relation,  # type: ignore[arg-type]
                    rationale=rationale,
                )
            )
        return out


async def run_argue(
    state: GnosisState,
    *,
    settings: Any = None,
    publish_event: bool = True,
) -> dict[str, Any]:
    """Functional shim over :class:`ResearchArgueNode` for LangGraph.

    Mirrors :func:`run_critique` / :func:`run_deliver` so the graph
    builder can write ``g.add_node("stage_argue", run_argue)``.
    """
    node = ResearchArgueNode(settings=settings, publish_event=publish_event)
    return await node(state)
