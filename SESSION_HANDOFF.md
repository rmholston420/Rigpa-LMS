# SESSION_HANDOFF.md — rewrite at end of every session

## Phase status
Phase 0: DONE. Phase 1: NOT STARTED.

## Last green commit
0b72b63 phase(0): add docs/SLICE_TEMPLATE.md and docs/PHASES.md

## Phase 0 commits on main (newest first)
- 0b72b63 phase(0): add docs/SLICE_TEMPLATE.md and docs/PHASES.md
- 5eb6786 phase(0): add AGENTS.md, SESSION_HANDOFF.md, IDENTITY.toml skeleton
- d7b0d83 phase(0): add docs/adr/0001-0005 — five ratified ADRs verbatim
- v0-pre-merge tag → d97c3da (baseline before Phase 0)

## Deviations from spec
- Local remote URL uses the agent-proxy host (sandbox limitation), not the canonical
  github.com URL. The GitHub-side rename succeeded; on the user's Colossus the local
  remote should be set to https://github.com/rmholston420/Rigpa-LMS.git (or SSH
  equivalent) with: `git remote set-url origin https://github.com/rmholston420/Rigpa-LMS.git`
- Existing pre-Phase-0 AGENTS.md was replaced (not just created) by the ADR-045
  canonical version. Old content (referenced rigpa_lms package) is preserved in
  git history via the v0-pre-merge tag.

## Phase 0 completion summary
- v0-pre-merge tag pushed to origin.
- Repo renamed Rigpa-v3 → Rigpa-LMS on GitHub.
- Local remote: https://github.com/rmholston420/Rigpa-LMS.git
- 7 source repos archived: Gnosis-KB, Neurolink-v1, Rigpa-v2, MuseLink,
  rigpa-v0.1, MythOS, uia-research-agent.
- docs/adr/0001-0005.md (ADRs 001-005 verbatim).
- AGENTS.md, SESSION_HANDOFF.md, IDENTITY.toml skeleton at repo root.
- docs/SLICE_TEMPLATE.md and docs/PHASES.md created.

## Phase 1 entry point
Branch: git checkout -b phase/1-kernel-cleanup
Read: AGENTS.md, then this file, then plan §12 items 4-12, then §20.9 items 45-53.

## Phase 1 blockers (must land before Phase 2 — plan §20.9)
- [ ] Root pyproject.toml with uv workspace config (ADR-005, item 4).
- [ ] Delete plugins/base.py ABC; add core/plugins.py Protocol (ADR-001, item 6).
- [ ] domains/goals → domains/cetana; add resources.py + budgets.py (item 5).
- [ ] core/llm.py → core/llm/ package with gateway.py (item 7).
- [ ] infra/quadlet/vllm.container (item 8).
- [ ] Full IDENTITY.toml content (ADR-041, item 46).
- [ ] domains/tektos → domains/forge (ADR-039, item 45).
- [ ] APEX domain promotion with Intention model (ADR-038, item 47).
- [ ] Versioned event schemas + SchemaRegistry (ADR-042, item 48).
- [ ] TimescaleDB swap in compose files (ADR-037, item 49).
- [ ] docs/CODING_STANDARD.md + pre-commit (ADR-025, item 37).
- [ ] register_models() convention (G-02). make doctor exits 0. CI green.

## Open questions for user
- Fill IDENTITY.toml vows/non-negotiables before Phase 1 boot validation is wired.
- SSH or HTTPS remote preference on Colossus?
