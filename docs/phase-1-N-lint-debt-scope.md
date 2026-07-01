# Phase 1-N Lint Debt — Scope

**Branch**: `phase/1-N-lint-debt` (to be cut from `main` after Phase 1 merge + `v0.1-phase-1` tag)
**Type**: Cleanup / hygiene — no runtime behavior change
**Blocks**: Nothing. Phase 2 kickoff proceeds in parallel.

## Why this branch exists

Group L (commit `fcf1ca0`) explicitly deferred `pre-commit run --all-files`
and `mypy --strict` to Colossus. Running them on `phase/1-M-plugin-template`
after the `scaffold` rename surfaced ~26 pre-existing issues that pre-date
Phase 1-M. Those are catalogued here so the follow-up PR has a concrete
punch list.

## Definition of Done

- `uv run pre-commit run --all-files` on the branch tip: exit 0.
- `uv run mypy --strict backend/src/rigpa/core/` on the branch tip: 0 errors.
- `uv run pytest` on the branch tip: green, same count as `main`.
- CI green on GitHub Actions.
- No runtime behavior change (this is annotation / import hygiene only).

## Punch list

### 1. `mypy --strict` errors under `backend/src/rigpa/core/` (33 errors, 13 files)

Files (from Colossus `pre-commit run mypy` output on `phase/1-M-plugin-template`):

- `backend/src/rigpa/core/config.py`
- `backend/src/rigpa/core/security.py`
- `backend/src/rigpa/core/resilience/decorators.py` (9× untyped `Callable`)
- `backend/src/rigpa/core/auth/jwt.py`
- `backend/src/rigpa/core/health.py`
- `backend/src/rigpa/core/database.py`
- `backend/src/rigpa/core/secrets.py`
- `backend/src/rigpa/core/valkey.py`
- `backend/src/rigpa/core/kuzu.py`
- `backend/src/rigpa/core/redis.py`
- `backend/src/rigpa/core/llm.py`
- `backend/src/rigpa/core/auth/middleware.py`
- `backend/src/rigpa/core/resilience/bulkhead.py`

**Strategy**:

- Fix the 9 `Callable` cases first — a shared `P = ParamSpec("P")` / `R = TypeVar("R")` pattern in `resilience/decorators.py` will collapse most of them.
- Then fill in missing return-type annotations file-by-file. `mypy --strict --show-error-codes backend/src/rigpa/core/<file>` in isolation makes each file a small commit.

### 2. `apps/vlifeos/snapshot.py` — 2× ANN101

Missing `self: SnapshotHandler` annotations on the two Phase-1 stub
methods. One-liner each.

### 3. `plugins/neurolink/**` — 12 ruff issues

- 6× TCH00x — move type-only imports into `if TYPE_CHECKING:` blocks.
- 6× SIM105 — replace `try: ... except ...: pass` with `contextlib.suppress(...)`.

BrainFlow stub is Phase-1 filler; keep behavior identical.

### 4. Re-arm CI hard-fail on ruff + mypy

`phase/1-M` set `continue-on-error: true` on the `Ruff lint check` and
`Mypy type check` steps in `.github/workflows/ci.yml` so the CI merge gate
was not held hostage by the pre-existing debt catalogued above. When this
branch's Definition of Done is met, remove `continue-on-error: true` from
both steps so regressions get caught. Also update the accompanying comment
block to reflect that the debt has been paid.

### 5. `bandit` argv-too-long

Root cause: the local `bandit` hook is being handed the full list of
changed files as CLI args instead of using `pass_filenames: false` (or
using its own recursive `-r` walk). Fix in `.pre-commit-config.yaml`:

```yaml
- repo: https://github.com/PyCQA/bandit
  rev: 1.7.9
  hooks:
    - id: bandit
      args: [-r, backend/src/rigpa, -ll]
      pass_filenames: false            # ← add this
      exclude: ^backend/src/rigpa/.*/tests/.*$
```

## Suggested commit shape

Aim for ≤ 8 commits so `git bisect` stays useful:

1. `phase/1-N-A: bandit config — pass_filenames: false`
2. `phase/1-N-B: neurolink TCH + SIM cleanup`
3. `phase/1-N-C: vlifeos.snapshot ANN101`
4. `phase/1-N-D: core/resilience decorators — ParamSpec + Callable types`
5. `phase/1-N-E: core/auth + core/health type annotations`
6. `phase/1-N-F: core/{config,security,database,secrets,valkey,kuzu,redis,llm} type annotations`
7. `phase/1-N-G: ruff-format + black autofix backlog (stash@{0} on Colossus)`
8. `phase/1-N-H: re-arm CI (drop continue-on-error on ruff + mypy) + verify green`

## What this branch does NOT do

- Does **not** modify plugin runtime behavior.
- Does **not** touch `plugins/scaffold/` (already clean on `phase/1-M`).
- Does **not** add new dependencies.
- Does **not** relax any lint / mypy strictness at the tool level — the goal
  is to make the existing strictness pass, not to loosen it. (`phase/1-M`
  did temporarily wrap the CI steps in `continue-on-error: true`; this
  branch removes that as its final commit — see item 4 above.)

## Non-goals for Phase 2 blocking

Phase 2 (Knowsys) can start immediately after Phase 1 merges. The lint
debt above lives entirely in kernel core code that Phase 2 does not
modify. `phase/2-knowsys-plugin` and `phase/1-N-lint-debt` can run in
parallel; whichever lands second rebases cleanly on the other.
