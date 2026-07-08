Status: Plan for review. No code cut yet.
Depends on: validated governance baseline on branch phase10-vsm-governance-hardening
Maps to: Phase 10 Slice 10.A constitution amend/sign flow completion

# Slice 10.A – Constitution amend/sign backend completion

## Goal

Replace constitution amendment stubs with a real local round-trip:
1. Accept a proposed constitution amendment.
2. Generate a challenge bound to canonical JSON.
3. Verify a submitted signature against that challenge.
4. Mark the challenge ratified and return a real response object.

## Repo reality

- Constitution read endpoints are implemented.
- Constitution mutation endpoints are stubbed.
- Current service only serves checked-in genesis version 1.
- Frontend governance plugin does not yet exist, but the plugin registration seam is clear in the shell.

## Scope for this slice

- Add amendment request/response schemas.
- Add challenge creation and retrieval logic in the constitution service.
- Implement POST /api/v1/governance/constitution/amend.
- Implement POST /api/v1/governance/constitution/amend/{challenge_id}/sign.
- Add router tests for successful challenge creation, successful signing path, invalid signature rejection, unknown challenge rejection, and replay rejection.

## Out of scope

- Cedar bundle flow
- Quotas
- Flags
- Algedonic channel
- Full DB persistence for multiple ratified versions
- Frontend governance plugin implementation

## Follow-up slice

After backend round-trip is green, add the first governance frontend plugin with:
- Constitution Viewer
- Amend Wizard
