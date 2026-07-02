/**
 * Gnosis Zustand slice (per ADR-010 state isolation rule).
 *
 * Namespace: `gnosis` (equal to `RigpaFrontendPlugin.name`).
 *
 * Cross-plugin state access is not allowed via direct imports of this
 * module from other plugins; use the documented selectors exported here.
 *
 * Drives the poll-based research workflow backed by the mounted SDK
 * endpoints: `startResearch` (POST /gnosis/research) fires a background job
 * and stores the returned id + initial status; `pollJob` (GET
 * /gnosis/research/{job_id}) advances status/stages/result/error until a
 * terminal state. Every network call flows through the shared
 * `createRigpaClient` factory (ADR-010: no hand-rolled API contracts). The
 * setInterval poll loop lives in `ResearchView`, which clears it on terminal
 * state and on unmount. WebSocket streaming is deferred — poll-only.
 */
import { create } from "zustand";
import { createRigpaClient, ResearchStatus } from "@sdk";

export type ResearchResult = Record<string, unknown>;

/** Frozen claim→claim relation vocabulary (Layer 3, Slice C.3). */
export type ClaimRelation = "supports" | "contradicts" | "refines";

const CLAIM_RELATIONS: readonly ClaimRelation[] = [
  "supports",
  "contradicts",
  "refines",
];

/** One node in the argument graph — a finalised claim. */
export interface ClaimGraphNode {
  id: string;
  text: string;
}

/** One directed claim→claim edge in the argument graph. */
export interface ClaimGraphEdge {
  source: string;
  target: string;
  relation: ClaimRelation;
  rationale: string | null;
}

/** The Layer-3 argument graph extracted from ``result_json.graph``. */
export interface ClaimGraph {
  nodes: ClaimGraphNode[];
  edges: ClaimGraphEdge[];
}

const client = createRigpaClient({ baseUrl: "" });

/** Terminal statuses that end the poll loop. */
export const TERMINAL_STATUSES: readonly ResearchStatus[] = [
  ResearchStatus.completed,
  ResearchStatus.failed,
];

export function isTerminalStatus(status: ResearchStatus | null): boolean {
  return status !== null && TERMINAL_STATUSES.includes(status);
}

export interface GnosisState {
  namespace: "gnosis";
  activeJobId: string | null;
  jobStatus: ResearchStatus | null;
  stagesCompleted: string[];
  result: ResearchResult | null;
  errorMessage: string | null;
  isSubmitting: boolean;
  isPolling: boolean;

  startResearch: (question: string, depth: number) => Promise<void>;
  pollJob: (jobId: string) => Promise<void>;
  reset: () => void;
}

const INITIAL = {
  activeJobId: null,
  jobStatus: null,
  stagesCompleted: [],
  result: null,
  errorMessage: null,
  isSubmitting: false,
  isPolling: false,
} satisfies Partial<GnosisState>;

export const useGnosisStore = create<GnosisState>((set) => ({
  namespace: "gnosis",
  ...INITIAL,

  startResearch: async (question, depth) => {
    set({
      isSubmitting: true,
      errorMessage: null,
      result: null,
      stagesCompleted: [],
    });
    const { data, error } = await client.POST("/api/v1/gnosis/research", {
      body: { question, depth },
    });
    if (error !== undefined || data === undefined) {
      set({
        isSubmitting: false,
        isPolling: false,
        jobStatus: ResearchStatus.failed,
        errorMessage: "Research request failed.",
      });
      return;
    }
    set({
      isSubmitting: false,
      isPolling: true,
      activeJobId: data.id,
      jobStatus: data.status,
      stagesCompleted: data.stages_completed ?? [],
      result: data.result_json ?? null,
      errorMessage: data.error_message ?? null,
    });
  },

  pollJob: async (jobId) => {
    const { data, error } = await client.GET(
      "/api/v1/gnosis/research/{job_id}",
      { params: { path: { job_id: jobId } } },
    );
    if (error !== undefined || data === undefined) {
      set({
        isPolling: false,
        jobStatus: ResearchStatus.failed,
        errorMessage: "Failed to poll research job.",
      });
      return;
    }
    const terminal = isTerminalStatus(data.status);
    set({
      jobStatus: data.status,
      stagesCompleted: data.stages_completed ?? [],
      result: data.result_json ?? null,
      errorMessage: data.error_message ?? null,
      isPolling: !terminal,
    });
  },

  reset: () => set({ ...INITIAL }),
}));

// ---- Documented selectors (external consumers only through these) ----

export const selectGnosisActiveJobId = (s: GnosisState) => s.activeJobId;
export const selectGnosisJobStatus = (s: GnosisState) => s.jobStatus;
export const selectGnosisStagesCompleted = (s: GnosisState) =>
  s.stagesCompleted;
export const selectGnosisResult = (s: GnosisState) => s.result;

/**
 * Parse the additive Layer-3 argument graph from ``result_json.graph``.
 *
 * Returns ``null`` when the result is absent or has no ``graph`` block
 * (pre-C.3 runs). Returns a graph with an empty ``edges`` list when the
 * ARGUE stage was skipped/degraded but nodes exist. Malformed entries are
 * dropped defensively so a bad payload never throws in render.
 */
export function selectGnosisGraph(s: GnosisState): ClaimGraph | null {
  const raw = s.result?.graph;
  if (raw === null || typeof raw !== "object") return null;
  const obj = raw as { nodes?: unknown; edges?: unknown };

  const nodes: ClaimGraphNode[] = Array.isArray(obj.nodes)
    ? obj.nodes.flatMap((n) => {
        if (n === null || typeof n !== "object") return [];
        const { id, text } = n as { id?: unknown; text?: unknown };
        if (typeof id !== "string") return [];
        return [{ id, text: typeof text === "string" ? text : "" }];
      })
    : [];

  const edges: ClaimGraphEdge[] = Array.isArray(obj.edges)
    ? obj.edges.flatMap((e) => {
        if (e === null || typeof e !== "object") return [];
        const { source, target, relation, rationale } = e as {
          source?: unknown;
          target?: unknown;
          relation?: unknown;
          rationale?: unknown;
        };
        if (typeof source !== "string" || typeof target !== "string") {
          return [];
        }
        if (!CLAIM_RELATIONS.includes(relation as ClaimRelation)) return [];
        return [
          {
            source,
            target,
            relation: relation as ClaimRelation,
            rationale: typeof rationale === "string" ? rationale : null,
          },
        ];
      })
    : [];

  return { nodes, edges };
}
export const selectGnosisErrorMessage = (s: GnosisState) => s.errorMessage;
export const selectGnosisIsSubmitting = (s: GnosisState) => s.isSubmitting;
export const selectGnosisIsPolling = (s: GnosisState) => s.isPolling;
