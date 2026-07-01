# Contemplative State Ontology (ADR-041)

This document defines the six **contemplative state categories** that the
kernel treats as first-class. They are surfaced through two collaborating
artifacts:

* :class:`rigpa.protocols.meditation.MeditationState` — the enum of states.
* :class:`rigpa.protocols.contemplative.ContemplativeState` — the structural
  Protocol that real adapters (Phase 3 neurolink hardware bindings) implement.

The kernel itself does not infer state — it only consumes adapter outputs.

## Categories

### 1. ACTIVE

Default. No meditation session in progress. Ordinary scheduling applies. All
domains may write user-visible state, dispatch background work, and surface
notifications.

### 2. ENTERING

Practitioner is preparing to begin formal practice. The kernel switches to a
quieter posture: non-critical writes pause, lower-priority notifications are
deferred, and any high-evidence-threshold Intention mutation is held until at
least `ACTIVE` resumes.

### 3. SHAMATHA

Calm-abiding (Skt. *śamatha*, Tib. *zhi gnas*). Focused attention on a single
object (typically breath). The kernel treats this as a **deep** and
**protected** state:

* Only tasks marked `meditation_safe = True` run.
* Forge schedulers pause non-essential jobs.
* magi suppresses proactive UI surfaces; reactive answers still allowed.

### 4. VIPASHYANA

Insight (Skt. *vipaśyanā*, Tib. *lhag mthong*). Analytical examination of the
nature of phenomena. Same kernel gating as `SHAMATHA`, plus:

* Reflective logging is suppressed (avoid contaminating the practice with
  observer effects).
* gnosis halts knowledge-graph mutations that originated this session.

### 5. RIGPA

Pure awareness — the namesake of the system. The kernel runs in absolute
minimum mode:

* No background writes anywhere in the system.
* All non-critical I/O is paused.
* Hardware sensors continue passive recording but produce no derived events
  until the practitioner exits this state.

### 6. INTEGRATION

Post-session. The practitioner is returning to ordinary cognition. The kernel
gradually re-enables scheduling: low-priority writes resume first, then
notifications, then full scheduling once the session is closed.

## Derived predicates

The :class:`ContemplativeState` Protocol exposes two predicates that adapters
must implement:

* `is_deep()` — `True` for `SHAMATHA`, `VIPASHYANA`, `RIGPA`. Schedulers raise
  their evidence threshold before mutating user-visible state in these.
* `is_protected()` — `True` whenever scheduled tasks should pause. Typical
  policy treats every state other than `ACTIVE` as protected.

## Event surface

State transitions emit `meditation.state.changed` events on the kernel event
bus (schema registered in `rigpa.protocols.events.meditation.v1`). The payload
carries `previous_state`, `new_state`, optional `session_id`,
`duration_seconds`, and the precise `changed_at` timestamp so consumers can
reconcile latency.

## Phase-1 status

Phase 1 ships only the enum, the Protocol surface, and the event schema. No
hardware is wired; transitions in development come from explicit test
fixtures or future manual UI controls. Phase 3 (neurolink) wires Muse / Moltbook
EEG features to a real adapter conforming to `ContemplativeState`.
