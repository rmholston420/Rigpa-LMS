/**
 * Magi SSE wire types + local view models (Slice 5.11).
 *
 * These cover ONLY the council SSE stream shapes and the in-memory chat
 * view models. REST request/response types for thread history come from
 * the generated SDK `paths` (see sdk-augment.d.ts) — they are NOT
 * redeclared here (ADR-010: no hand-rolled API contracts).
 *
 * The real council contract is POST /magi/council returning
 * text/event-stream (see plugins/magi/src/rigpa_magi/router.py):
 *   - repeated `data: {"delta":"<chunk>"}` frames, then
 *   - a terminal `event: done` frame carrying the aggregate resolution.
 */

/** Resolution strategies mirrored from the backend `ResolutionStrategy`. */
export const RESOLUTION_STRATEGIES = [
  "UNANIMOUS",
  "MAJORITY",
  "WEIGHTED",
  "FIRST_HIGH_CONFIDENCE",
  "ARBITER",
] as const;

export type ResolutionStrategy = (typeof RESOLUTION_STRATEGIES)[number];

/** Default councillor roster ids (seeds/default_councillors.yaml). */
export const DEFAULT_COUNCILLOR_IDS = [
  "caspar",
  "balthasar",
  "melchior",
] as const;

/** Payload of a `data:` delta frame. */
export interface SSEDeltaFrame {
  delta: string;
}

/** Payload of the terminal `event: done` frame (aggregate resolution). */
export interface CouncilResolutionDone {
  council_id: string;
  strategy_used: string;
  dissent_summary: string | null;
  evidence_refs: string[];
}

export type ChatRole = "user" | "assistant";

/** One rendered chat message in the Magi thread. */
export interface ChatMessageView {
  id: string;
  role: ChatRole;
  content: string;
  evidenceRefs: string[];
}

/** Terminal error surfaced by the SSE stream (no infinite retry). */
export interface StreamError {
  message: string;
  status?: number;
}
