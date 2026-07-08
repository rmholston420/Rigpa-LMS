
---

## Workflow and session discipline

Rigpa-LMS work is driven by the phase specs in this directory, but there is a
shared workflow that applies to every session:

- Overall workflow and branching rules are documented in `docs/WORKFLOW.md`.
- Phase ordering and dependencies live in `docsPHASES.md`.
- End-of-session handoff (phase status, last green commit, next entry point)
  is recorded in `SESSIONHANDOFF.md` at the repo root.
- Per-session activity (branches, PRs, commands, local verification on
  Collosus) is logged in `docs/SESSIONPROGRESS.md`.

Before starting any new session:

1. Read `AGENTS.md` and `docs/WORKFLOW.md` for standing context and workflow.
2. Open the relevant `phase-NN-*.md` spec and run its Session preamble.
3. Use `SESSIONHANDOFF.md` plus `docs/SESSIONPROGRESS.md` to resume from the
   last completed slice and to decide the next optimal branch/PR.
