"""Deterministic ``ResearchReport`` assembly (Slice 4.9, no LLM).

Slice 4.9 needs a report body concrete enough to pass spec §4.H
acceptance criteria #1 ("non-empty sections") and #2 ("all claims have
``provenance.source_url``") without pulling in an LLM call. The
``uia-research-agent`` port referenced in §4.H "Files added/modified"
can wait — Slice 4.M will replace the pure-Python assembly below with
a real prompted writer, at which point this module becomes an
LLM-backed prompt module. The public surface (``build_report``) stays
stable across that transition.

Design notes:

* Deterministic. Given the same ``SynthesisOutput`` /
  ``ResearchScope`` inputs, the output is byte-identical. This makes
  the DELIVER tests trivially assertable.
* Section grouping keyed by :class:`ResearchScope.sub_questions`.
  Each sub-question becomes one :class:`ReportSection`. Claims are
  assigned to the first sub-question whose keyword overlap with the
  claim text is highest; ties break on lower index. Claims that match
  no sub-question fall into a final ``"Additional findings"`` section.
* Only ``validated=True`` claims are considered by default (via the
  ``validated_claim_ids`` set). Rejected claims are dropped from
  sections but retained in ``ResearchReport.claims`` so the audit
  trail survives.
* No dependency on ``httpx``, LangGraph, or the event bus — imports
  are limited to the pipeline schema module. Keeps
  ``test_report_writer.py`` a pure unit-level check.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from rigpa_gnosis.pipeline.schemas import (
    Claim,
    CritiqueReport,
    ReportSection,
    ResearchReport,
    ResearchScope,
    SynthesisOutput,
    ValidationReport,
)

__all__ = [
    "build_report",
    "build_sections",
    "make_title",
    "make_executive_summary",
]


_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9]{2,}")


def _tokenise(text: str) -> set[str]:
    """Lower-cased alpha tokens of length ≥ 3 for keyword overlap.

    Deliberately minimalist — no stemming, no stopword list — because
    the assembly is a placeholder for the eventual LLM port. Slice 4.M
    replaces this heuristic wholesale.
    """
    return {tok.lower() for tok in _WORD_RE.findall(text or "")}


def _assign_claim_to_section(
    claim_text: str,
    sub_questions: list[str],
) -> int:
    """Return the index of the best-fit sub-question, or ``-1``.

    Uses simple token-set overlap. ``-1`` means "no sub-question
    matched" — the caller drops such claims into an ``"Additional
    findings"`` bucket.
    """
    ct = _tokenise(claim_text)
    if not ct:
        return -1
    best_idx = -1
    best_overlap = 0
    for idx, sq in enumerate(sub_questions):
        overlap = len(ct & _tokenise(sq))
        if overlap > best_overlap:
            best_overlap = overlap
            best_idx = idx
    return best_idx


def build_sections(
    *,
    scope: ResearchScope,
    synthesis: SynthesisOutput,
    validated_claim_ids: set[str],
) -> list[ReportSection]:
    """Group ``synthesis.claims`` into per-sub-question sections.

    Only claim IDs present in ``validated_claim_ids`` land in a
    section — the rejected claims still appear in
    :attr:`ResearchReport.claims` but the sections render the
    "delivered" set. Sections with zero claims are dropped so the
    returned list is always non-empty when at least one validated
    claim exists (spec §4.H acceptance #1).

    A synthetic ``"Additional findings"`` section catches any
    validated claim that overlaps no sub-question keyword.
    """
    if not synthesis.claims:
        return []

    validated = [c for c in synthesis.claims if c.claim_id in validated_claim_ids]
    if not validated:
        return []

    buckets: dict[int, list[Claim]] = {i: [] for i in range(len(scope.sub_questions))}
    extras: list[Claim] = []
    for claim in validated:
        idx = _assign_claim_to_section(claim.text, scope.sub_questions)
        if idx == -1:
            extras.append(claim)
        else:
            buckets[idx].append(claim)

    sections: list[ReportSection] = []
    for idx, sq in enumerate(scope.sub_questions):
        claims = buckets[idx]
        if not claims:
            continue
        prose = " ".join(c.text for c in claims)
        # ReportSection.prose is capped at 4000 chars.
        if len(prose) > 4000:
            prose = prose[:3997] + "..."
        sections.append(
            ReportSection(heading=sq, prose=prose, claims=claims)
        )

    if extras:
        prose = " ".join(c.text for c in extras)
        if len(prose) > 4000:
            prose = prose[:3997] + "..."
        sections.append(
            ReportSection(
                heading="Additional findings",
                prose=prose,
                claims=extras,
            )
        )

    return sections


def make_title(scope: ResearchScope) -> str:
    """Derive a report title from the refined scope query.

    Slice 4.9 uses the refined query verbatim (trimmed to 500 chars,
    matching :attr:`ResearchReport.title.max_length`). Slice 4.M will
    replace this with an LLM-prompted title.
    """
    title = (scope.refined_query or "Untitled research").strip()
    if len(title) > 500:
        title = title[:497] + "..."
    return title


def make_executive_summary(synthesis: SynthesisOutput) -> str:
    """Return the synthesis prose, trimmed to the summary length cap.

    Slice 4.9 reuses :attr:`SynthesisOutput.synthesis_prose` directly —
    the SYNTHESIZE stage already produces a paragraph-length summary.
    Slice 4.M will regenerate a dedicated summary.
    """
    prose = (synthesis.synthesis_prose or "").strip()
    if len(prose) > 4000:
        prose = prose[:3997] + "..."
    return prose


def build_report(
    *,
    scope: ResearchScope,
    synthesis: SynthesisOutput,
    validation: ValidationReport,
    critique: CritiqueReport,
    completed_at: datetime | None = None,
) -> ResearchReport:
    """Assemble the final :class:`ResearchReport` for the DELIVER stage.

    Pure function — no I/O, no event emit. The DELIVER node calls this
    and then handles persistence + event publication on the returned
    payload.

    Args:
        scope: The frozen SCOPE output.
        synthesis: The SYNTHESIZE output (source of claims + prose).
        validation: The VALIDATE report. Only claims whose
            :attr:`ClaimValidationResult.validated` is True are
            included in section bodies. Rejected claims still appear
            in :attr:`ResearchReport.claims` for the audit trail.
        critique: The CRITIQUE report. Attached to the report so
            consumers can inspect the adversarial-review outcome.
        completed_at: Wall-clock timestamp for :attr:`ResearchReport.\
completed_at`. Defaults to ``datetime.now(timezone.utc)``.

    Returns:
        A ``ResearchReport`` with ``knowsys_note_id=None`` (Slice 4.10
        will populate this via the MCP write-back per debt D29).
    """
    validated_ids = {
        r.claim_id for r in validation.claim_results if r.validated
    }
    sections = build_sections(
        scope=scope,
        synthesis=synthesis,
        validated_claim_ids=validated_ids,
    )
    return ResearchReport(
        thread_id=synthesis.thread_id,
        title=make_title(scope),
        executive_summary=make_executive_summary(synthesis),
        sections=sections,
        claims=list(synthesis.claims),
        critique_report=critique,
        validation_report=validation,
        scope=scope,
        knowsys_note_id=None,
        completed_at=completed_at or datetime.now(timezone.utc),
    )
