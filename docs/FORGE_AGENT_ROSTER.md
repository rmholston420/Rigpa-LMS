# Forge Agent Roster (ADR-031, ADR-039)

Canonical roster for Forge-led autonomous builds. Supersedes the prior
roster file per ADR-039 (Forge rename).

## Tier-1 builds (all 14 roles required)

1.  Orchestrator
2.  Policy
3.  Researcher
4.  Architect
5.  Planner
6.  Backend Coder
7.  Frontend Coder
8.  DevOps
9.  Tester
10. Debugger
11. Reviewer / Critic
12. Benchmark Evaluator
13. Prompt Optimizer
14. Provenance / Compliance

## Tier-2 builds

Roles **3 (Researcher)** and **12 (Benchmark Evaluator)** may be dropped.

## Default policy profile: podman-first

**hard_constraints**

- Podman, rootless preferred
- No `:latest` tags in production
- No host network mode in production
- No privileged containers
- No `--cap-add SYS_ADMIN`

**soft_preferences**

- Quadlet over compose for production
- Compose for dev
- Single-binary services where possible
- OTel everywhere

**review_rules**

- Human review required for any constitution change (ADR-006 / ADR-021)
- Human review required for any BLE-protocol-adjacent change (ADR-034)
- Human review required for any Cedar policy change

## References

- ADR-031 — Multi-agent build roster
- ADR-039 — Forge rename
- `docs/SLICE_TEMPLATE.md` — slice input format
