# Gnosis research pipeline

**Two different pipelines in Rigpa-LMS share the word "stage." Do not
conflate them.**

## The Gnosis research pipeline (this package)

Built in Slices 4.3–4.8. Ports and extends the LangGraph flow salvaged
from `rmholston420/uia-research-agent`. Six stages:

```
SCOPE → SEARCH → SYNTHESIZE → VALIDATE → CRITIQUE → DELIVER
```

- **SCOPE** (Slice 4.3) — turns `raw_query` into a structured
  `ResearchScope` (refined query, 2–6 sub-questions, budgets, tags).
- **SEARCH** (Slice 4.4) — retrieves candidate documents via Knowsys
  vector search (three-vector hybrid; see Integration Plan §19.4).
- **SYNTHESIZE** (Slice 4.5) — LLM condenses retrieved evidence into
  answer candidates, using `EmbeddingService` from Gnosis itself
  (single embedding authority per ADR-036 / §20.1).
- **VALIDATE** (Slice 4.6) — cross-checks each claim against sources.
- **CRITIQUE** (Slice 4.7) — adversarial pass; flags weaknesses.
- **DELIVER** (Slice 4.8) — produces the final research artefact + emits
  the terminal `gnosis.research.stage_complete` envelope.

Every stage publishes `gnosis.research.stage_complete` on the shared
in-process `EventBus` (ADR-042 schema in
`rigpa.protocols.events.gnosis.v1.stage_complete`). The Twin State
Snapshot's `epistemic` axis (§20.4) aggregates these envelopes.

## The ADR-030 six-stage epistemic pipeline (elsewhere)

A **different** pipeline that lives platform-wide, not in Gnosis. Six
stages:

```
ENCOUNTER → RECOGNIZE → ARCHITECT → BUILD → VALIDATE → LEVEL UP
```

- Owner: APEX + platform kernel, not Gnosis.
- Purpose: continual self-improvement of the platform itself.
- Meeting point with Gnosis: Slice 4.11 hooks Gnosis's DELIVER output
  into ADR-030's ENCOUNTER stage via `TwinStateSnapshot.epistemic`.

If a future spec mentions "the six-stage epistemic pipeline" without a
qualifier, it means ADR-030 — **not** the pipeline in this package.
Recorded as reconciliation D14.
