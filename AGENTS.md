# AGENTS.md — Standing context for all agents
# Read at the start of every Computer / Claude Code / Codex / Forge session.

## Repo identity
Name: Rigpa-LMS (renamed from Rigpa-v3 in Phase 0). Owner: rmholston420.
URL: https://github.com/rmholston420/Rigpa-LMS
Python package: `rigpa` (do NOT rename — renaming breaks all imports).
North Star (ADR-045): "Does this make Rigpa-LMS a better Personal Assistant and Life
Management System for a Tibetan Buddhist Lama who is also a systems scientist and developer?"

## Architecture
Three tiers: Colossus HW / Rigpa platform (kernel+plugins) / VLifeOS app (Phase 10+).
Kernel: FastAPI + SQLAlchemy 2 async + Pydantic v2. Package: `rigpa`.
Five domains + APEX: neurolink, gnosis, magi, gutoe, forge, apex.
Plugins: knowsys, gnosis, magi, forge, biolink, healthlink, vlife.
LLM: LiteLLM → SGLang → vLLM → Ollama (ADR-016, ADR-045).
Graph: KuzuDB Vela fork primary; Neo4j fallback (ADR-017).
Vector: Qdrant primary; pgvector secondary <5M vectors (ADR-019, ADR-036).
DB: TimescaleDB-pg16 (ADR-037). Containers: Podman rootless dev/prod; Docker CI.

## Build discipline (ADR-045)
One Computer session per slice or phase. Commit between sessions.
Rewrite SESSION_HANDOFF.md at end of every session.
Slices over phases from Phase 2 onward. Template: docs/SLICE_TEMPLATE.md.
Slice size: 5–300 LOC net change. ChangeApprovalTier: AUTONOMOUS/HUMAN_REVIEW/HUMAN_REQUIRED.

## Inviolable rules
IDENTITY.toml: HUMAN_REQUIRED to modify. Never auto-merge without passing tests (Phase 1+).
Never delete archived source repos or alter their history.
No multi-tenant logic (ADR-002). No SM-2 in production (FSRS only, ADR-018).
Preserve Source citations end-to-end in every report and document.

## Key files
SESSION_HANDOFF.md, IDENTITY.toml, docs/adr/, docs/PHASES.md,
docs/SLICE_TEMPLATE.md, Rigpa-LMS-Integration-Plan.md (read-only).

## Archived source repos (read-only after Phase 0; migrate to Rigpa-LMS)
Gnosis-KB → plugins/knowsys (Phase 2)
Neurolink-v1 → plugins/biolink (Phase 3)
Rigpa-v2 → salvage agents/resilience (Phase 5+)
MuseLink → plugins/biolink/neurolink/sessions (Phase 3)
rigpa-v0.1 → Magi council + GUTOE axioms (Phase 5+)
MythOS → plugins/vlife (Phase 8)
uia-research-agent → plugins/gnosis (Phase 4)

Workflow note
- Follow docs/WORKFLOW.md for branching, PR discipline, session logging,
  and end-of-session handoff procedure.
