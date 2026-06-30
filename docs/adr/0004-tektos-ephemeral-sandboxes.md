# ADR-004 — Ephemeral Tektos sandboxes with bind-mounted worktree

**Status:** Ratified 2026-06-29; superseded by ADR-039 which renames Tektos → Forge.
This ADR is preserved verbatim for historical traceability. References to "Tektos"
in this document mean the domain now called "Forge" in the codebase.

**Decision:** Every Tektos/Forge job runs in an ephemeral Podman container created
from a Quadlet template, with the per-job worktree bind-mounted from the existing
`rigpa-worktrees.volume`.

**Quadlet template location:** `infra/quadlet/tektos-job@.container` (Phase 6 deliverable).

**Consequences:**

- Each job runs rootless, with no host-network, with `ReadOnly=true` and
  `ReadWritePaths=/workspace/%i /tmp`, with `RemoveOnExit=true`.
- Resource limits (`MemoryMax=4G`, `CPUQuota=200%`) are rendered from the
  constitution at quadlet-write time via `governance.service`.
- The sandbox cannot reach Postgres / Qdrant / KuzuDB directly; only the backend
  HTTP API is reachable. Enforced by `Network=rigpa.network`.
- Phase 6 ships the Quadlet template + image build + `forge.sandbox.runner` module.
- Docker fallback: `quadlets-to-compose.py` emits a `docker run --rm` equivalent.

**Source:** Rigpa-LMS-Integration-Plan.md §10 (ADR-004), ratified 2026-06-29.
