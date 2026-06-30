# ADR-005 — Monorepo with plugins/ siblings

**Status:** Ratified 2026-06-29.

**Decision:** Rigpa-LMS is a single monorepo. Plugins live as sibling directories
under `plugins/`. No plugin gets its own GitHub repo for the foreseeable future.

**Workspace layout (final target):**

```
Rigpa-LMS/
├── pyproject.toml          # workspace root; uv workspaces: members=[backend, plugins/*]
├── Makefile
├── backend/                # kernel — package name `rigpa`
│   └── src/rigpa/
├── plugins/
│   ├── knowsys/
│   ├── gnosis/
│   ├── magi/
│   ├── forge/              # formerly tektos (ADR-039)
│   ├── biolink/
│   ├── healthlink/
│   └── vlife/
├── frontend/
├── docs/adr/
├── infra/
└── scripts/
```

**Consequences:**

- Use uv workspaces: root `pyproject.toml` declares
  `[tool.uv.workspace] members = ["backend", "plugins/*"]`. One lock file,
  one virtualenv, all plugins editable-installed. Lands in Phase 1.
- No `git submodule`, no cross-repo PRs, no version-pinning churn during year 1.
- Refactors that touch the kernel contract plus multiple plugins land as one atomic PR.
- If a plugin needs PyPI distribution, `uv build plugins/<name>` produces a
  standalone wheel from the per-plugin `pyproject.toml`.
- The 7 source repos are archived in Phase 0 and receive no new commits.

**Source:** Rigpa-LMS-Integration-Plan.md §10 (ADR-005), ratified 2026-06-29.
