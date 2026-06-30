# SLICE_TEMPLATE.md — 5-Axis Spec Slice Format

This is the canonical input format for Tektos/Forge and for Computer build specs
from Phase 2 onward (ADR-024, ADR-045). Slices below 5 LOC or above 300 LOC of
net change are rejected for re-slicing.

---

## Slice N.M — <name>

- **Capability:** <one observable, testable outcome — one sentence>
- **Seam:** <kernel/plugin boundary or filesystem surface touched>
- **Data contract:** <Pydantic models, DB migrations, event schemas affected; "none" if not applicable>
- **Risk:** <AUTONOMOUS | HUMAN_REVIEW | HUMAN_REQUIRED> — <one-line rationale and reversibility note>
- **Verification:** <AAA test file paths and test function names; "smoke check: <command>" if no unit tests>
- **Files added/modified:** <exact paths, one per line>
- **Commands (literal):**
  ```bash
  <every command verbatim; must be runnable without substitution>
  ```
- **Acceptance:** <observable side-effects that confirm the slice is complete>

---

## Authoring rules

1. One business capability per slice.
2. Net change 5–300 LOC. Reject and re-slice outside that range.
3. Declare ChangeApprovalTier at authoring time (ADR-043):
   - AUTONOMOUS: low-risk, fully reversible, all tests pass.
   - HUMAN_REVIEW: Forge prepares the change; user accepts or rejects.
   - HUMAN_REQUIRED: only the user may originate; Forge may only assist.
4. Data contract section must list every new Pydantic model, DB migration, and
   event schema, even if unchanged ("none" is a valid answer).
5. All file paths are relative to the repo root unless absolute.
6. Commands must be copy-pasteable verbatim; no `<placeholder>` substitutions.
7. Acceptance criteria must be independently verifiable shell commands or test runs.
