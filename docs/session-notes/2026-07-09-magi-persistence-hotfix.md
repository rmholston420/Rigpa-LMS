# 2026-07-09 — Magi persistence hotfix

## Context
A live-runtime Magi regression was investigated on `main` after backend validation showed that `/magi/council` completed successfully but did not persist conversation history. The persistence code and conversation-persistence tests already existed, so the problem was narrowed to runtime wiring rather than missing Slice 5.9 functionality.

## Root cause
The Magi plugin mounted the council router before the plugin session factory was available. That left the post-stream persistence seam inactive at startup, so live `/magi/council` requests resolved normally but wrote no persisted `magi_messages` history.

A second issue was also fixed in the history path: `current_user.id` could arrive as a string from auth overrides, while the thread lookup path expected a UUID-compatible principal value.

## Changes made
- Updated `plugins/magi/src/rigpa_magi/plugin.py` to set the Magi session factory before router mount.
- Updated `plugins/magi/src/rigpa_magi/router.py` to normalize `current_user.id` to `uuid.UUID` in the thread-history path.
- Preserved additive behavior: no orchestrator strategy changes, no SSE contract changes, and no migration changes.

## Verification
- Live verification confirmed `/magi/council` now persists thread history.
- Live verification confirmed `GET /api/v1/magi/threads/{thread_id}/messages` returns the expected `user` and `assistant` rows.
- Focused regressions passed, including conversation persistence, policy cache, and orchestrator coverage.
- Full Magi suite passed: `uv run pytest plugins/magi/tests -v` -> 276 passed.

## Git state
- Commit pushed to `main`: `0994031`
- Commit message: `fix(magi): enable persistence seam and normalize principal UUIDs`

## Cleanup
- Temporary `.bak` files were removed.
- Unintended local drift in `frontend/src/plugins/magi/hooks/useSSEStream.ts` was reverted.
- Repo ended clean on `main`.

## Follow-up
Two Phase 5 spec/repo mismatches remain to reconcile separately:
- The spec references `make test-phase-5`, but the current repo does not expose that target.
- The spec references `plugins/magi/frontend/`, but the current repo layout does not contain that path.

## Suggested next entry point
Start from `main`, then run:

```bash
git status --short
uv run pytest plugins/magi/tests/test_conversation_persistence.py -v
```

If phase tracking or release notes are being updated, record this as a runtime wiring hotfix for the existing Slice 5.9 persistence seam rather than a new feature.
