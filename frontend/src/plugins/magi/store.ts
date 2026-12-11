/**
 * Magi Zustand slice (per ADR-010 state isolation rule).
 *
 * Namespace: `magi` (equal to `RigpaFrontendPlugin.name`).
 *
 * Cross-plugin state access is not allowed via direct imports of this
 * module from other plugins; use the documented selectors exported here.
 *
 * Holds the active chat thread, the message log, the in-flight assistant
 * buffer streamed from POST /magi/council, the last done-frame resolution,
 * the inspector open/collapsed flag (collapsed by default), the selected
 * resolution strategy (persisted to localStorage), and the history cursor.
 */
import { create } from "zustand";
import { createRigpaClient } from "../../sdk";
import {
  RESOLUTION_STRATEGIES,
  type ChatMessageView,
  type CouncilResolutionDone,
  type ResolutionStrategy,
  type StreamError,
} from "./types";

const STRATEGY_STORAGE_KEY = "magi.selectedStrategy";
const DEFAULT_STRATEGY: ResolutionStrategy = "MAJORITY";

function loadInitialStrategy(): ResolutionStrategy {
  try {
    const stored = localStorage.getItem(STRATEGY_STORAGE_KEY);
    if (
      stored !== null &&
      (RESOLUTION_STRATEGIES as readonly string[]).includes(stored)
    ) {
      return stored as ResolutionStrategy;
    }
  } catch {
    // localStorage may be unavailable (SSR / privacy mode); fall back.
  }
  return DEFAULT_STRATEGY;
}

export interface MagiState {
  namespace: "magi";
  currentThreadId: string | null;
  messages: ChatMessageView[];
  /** In-flight assistant text streamed from delta frames. */
  streamingBuffer: string;
  isStreaming: boolean;
  lastResolution: CouncilResolutionDone | null;
  inspectorOpen: boolean;
  selectedStrategy: ResolutionStrategy;
  historyCursor: string | null;
  streamError: StreamError | null;

  ensureBackendThread: () => Promise<string>;
  setCurrentThreadId: (id: string | null) => void;
  setMessages: (messages: ChatMessageView[]) => void;
  appendMessage: (message: ChatMessageView) => void;
  appendHistoryPage: (messages: ChatMessageView[]) => void;
  setStreamingBuffer: (buffer: string) => void;
  appendStreamingDelta: (delta: string) => void;
  setIsStreaming: (streaming: boolean) => void;
  setLastResolution: (resolution: CouncilResolutionDone | null) => void;
  setInspectorOpen: (open: boolean) => void;
  toggleInspector: () => void;
  setSelectedStrategy: (strategy: ResolutionStrategy) => void;
  setHistoryCursor: (cursor: string | null) => void;
  setStreamError: (error: StreamError | null) => void;
  resetStream: () => void;
}

export const useMagiStore = create<MagiState>()((set, get) => ({
  namespace: "magi",
  currentThreadId: null,
  messages: [],
  streamingBuffer: "",
  isStreaming: false,
  lastResolution: null,
  inspectorOpen: false,
  selectedStrategy: loadInitialStrategy(),
  historyCursor: null,
  streamError: null,

  ensureBackendThread: async (): Promise<string> => {
    const existing = get().currentThreadId;
    if (existing !== null) return existing;

    const client = createRigpaClient({ baseUrl: "" }) as unknown as {
      POST: (
        path: "/api/v1/magi/threads",
        init: { body: { title: null } }
      ) => Promise<{ data?: { id: string }; error?: unknown }>;
    };

    const { data, error } = await client.POST("/api/v1/magi/threads", {
      body: { title: null },
    });

    if (error || !data) {
      throw new Error("Failed to create Magi thread");
    }

    const threadId = String(data.id);
    set({ currentThreadId: threadId });
    return threadId;
  },
  setCurrentThreadId: (id) => set({ currentThreadId: id }),
  setMessages: (messages) => set({ messages }),
  appendMessage: (message) =>
    set((s) => ({ messages: [...s.messages, message] })),
  appendHistoryPage: (messages) =>
    set((s) => ({ messages: [...messages, ...s.messages] })),
  setStreamingBuffer: (buffer) => set({ streamingBuffer: buffer }),
  appendStreamingDelta: (delta) =>
    set((s) => ({ streamingBuffer: s.streamingBuffer + delta })),
  setIsStreaming: (isStreaming) => set({ isStreaming }),
  setLastResolution: (lastResolution) => set({ lastResolution }),
  setInspectorOpen: (inspectorOpen) => set({ inspectorOpen }),
  toggleInspector: () => set((s) => ({ inspectorOpen: !s.inspectorOpen })),
  setSelectedStrategy: (selectedStrategy) => {
    try {
      localStorage.setItem(STRATEGY_STORAGE_KEY, selectedStrategy);
    } catch {
      // Non-fatal: persistence is best-effort.
    }
    set({ selectedStrategy });
  },
  setHistoryCursor: (historyCursor) => set({ historyCursor }),
  setStreamError: (streamError) => set({ streamError }),
  resetStream: () =>
    set({ streamingBuffer: "", isStreaming: false, streamError: null }),
}));

// ---- Documented selectors (external consumers only through these) ----

export const selectMagiMessages = (s: MagiState) => s.messages;
export const selectMagiStreamingBuffer = (s: MagiState) => s.streamingBuffer;
export const selectMagiIsStreaming = (s: MagiState) => s.isStreaming;
export const selectMagiLastResolution = (s: MagiState) => s.lastResolution;
export const selectMagiInspectorOpen = (s: MagiState) => s.inspectorOpen;
export const selectMagiSelectedStrategy = (s: MagiState) => s.selectedStrategy;
export const selectMagiCurrentThreadId = (s: MagiState) => s.currentThreadId;
export const selectMagiHistoryCursor = (s: MagiState) => s.historyCursor;
export const selectMagiStreamError = (s: MagiState) => s.streamError;

export { STRATEGY_STORAGE_KEY };
