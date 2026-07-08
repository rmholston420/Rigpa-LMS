WORKFLOW.md — Rigpa-LMS development workflow
===========================================

This document describes how work happens on Rigpa-LMS: branches, slices,
pull requests, local verification on Collosus, and session logging.

It complements:
- docsPHASES.md   — phase index and dependency graph
- docsSLICETEMPLATE.md — 5-axis slice format
- SESSIONHANDOFF.md — end-of-session handoff and next entry point
- docs/SESSIONPROGRESS.md — running per-session activity log
- AGENTS.md       — standing context for all agents
1. High-level rules
One phase at a time per long-running branch (see docsPHASES.md).

One slice per PR, following the 5-axis template in docsSLICETEMPLATE.md.

All work happens on branches; main is only updated via merged PRs.

Every session ends with:

Clean branch state (no uncommitted changes).

SESSIONHANDOFF.md rewritten.

Optional entry appended to docs/SESSIONPROGRESS.md.

2. Branch and PR naming
Phase branches: phaseN-descriptive-slug, e.g. phase1-kernel-cleanup-substrate.

Slice branches: slice-<phase>.<slice>-short-slug or a descriptive feature name, e.g.:

slice-5.11-frontend (Magi frontend tab + chat surface).

feat/gnosis-deliver-node (Gnosis DELIVER infra / runner).

PRs:

One PR per slice.

Title: Phase N Slice X.Y — short description.

Body: checklist mirroring the phase spec’s Definition of Done section.

3. Standard session flow
Every coding session follows this sequence:

Sync main and choose work

git checkout main

git pull --ff-only origin main

Decide next phase or slice based on docsPHASES.md and open PRs.

Check out the work branch

New slice: git switch -c slice-N.M-short-slug

Existing branch: git switch phaseN-something or git switch slice-N.M-short-slug.

Run the phase spec preamble

Open phase-NN-*.md for the relevant phase (e.g. phase-01-kernel-cleanup-and-substrate.md).

Run every command in section 0 Session preamble until green.

Implement and verify

Work slice-by-slice as defined in section 4 Detailed work plan slices of the phase spec.

After each slice:

Run the listed tests/commands.

Commit with slice-aligned message, e.g. phase1-A workspace tooling.

For frontend slices, verify on Collosus:

cd frontend && npm install && npm run build && npm test && cd ...

Push branch and open / update PR

git push origin <branch>

gh pr create (for new slices) or gh pr comment <number> (to update status).

Session end: handoff + log

Rewrite SESSIONHANDOFF.md:

Phase status (DONE, WIP, BLOCKED).

Last green commit SHA.

Completed / unfinished slices.

Next-session entry point (branch + file/line or spec section).

Append a dated entry to docs/SESSIONPROGRESS.md:

Branch, PR number.

Commands run.

Tests that passed.

Commits pushed.

Review status / next action.

4. PR lifecycle (per slice)
Prepare

Branch updated from main.

All slice acceptance tests green (per phase spec section 7).

Collosus verification completed when relevant.

Open PR

gh pr create --base main --head <branch> --title "...slice..." --body "<DoD checklist>".

Link tests and commands run in the body.

Review

Respond to review comments with additional commits.

Keep branch green (tests passing) after each change.

Merge

After approval and green CI:

gh pr merge --merge --delete-branch (standard case).

Local cleanup:

git checkout main && git pull --ff-only

git branch -d <branch>.

Post-merge

Update docsPHASES.md to mark phase status changes (e.g. Phase 5 DONE).

Add a summary entry for the merge in docs/SESSIONPROGRESS.md.

5. Files that define the workflow
docsPHASES.md: Phase index and dependencies; high-level plan.

docsSLICETEMPLATE.md: Canonical slice format; limits and approval tiers.

phase-NN-*.md: Per-phase build specs; slice-by-slice commands, tests, and DoD.

SESSIONHANDOFF.md: Single source of truth for current phase status and next entry point.

docs/SESSIONPROGRESS.md: Chronological log of what actually happened in each session (branches, PRs, commits, commands).

AGENTS.md: Architectural context and non-negotiables for any agent operating on the repo.
