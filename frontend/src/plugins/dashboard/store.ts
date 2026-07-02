/**
 * Dashboard Zustand slice (per ADR-010 state isolation rule).
 *
 * Namespace: `dashboard` (equal to `RigpaFrontendPlugin.name`).
 *
 * Cross-plugin state access is not allowed via direct imports of this
 * module from other plugins; use the documented selectors exported here.
 *
 * Backs the single read-only surface GET /api/v1/dashboard through the
 * shared `createRigpaClient` factory (ADR-010: no hand-rolled API
 * contracts). `fetchDashboard` stores the returned `DashboardPayload` (or an
 * error string) and manages `isLoading`. The mount fetch, the ~45s
 * auto-refresh interval, and the in-flight overlap guard live in
 * `DashboardView`, which clears the interval on unmount.
 */
import { create } from "zustand";
import { createRigpaClient, type components } from "@sdk";

export type DashboardPayload = components["schemas"]["DashboardPayload"];

const client = createRigpaClient({ baseUrl: "" });

export interface DashboardState {
  namespace: "dashboard";
  payload: DashboardPayload | null;
  isLoading: boolean;
  error: string | null;
  lastFetchedAt: string | null;

  fetchDashboard: () => Promise<void>;
  reset: () => void;
}

const INITIAL = {
  payload: null,
  isLoading: false,
  error: null,
  lastFetchedAt: null,
} satisfies Partial<DashboardState>;

export const useDashboardStore = create<DashboardState>((set) => ({
  namespace: "dashboard",
  ...INITIAL,

  fetchDashboard: async () => {
    set({ isLoading: true, error: null });
    const { data, error } = await client.GET("/api/v1/dashboard");
    if (error !== undefined || data === undefined) {
      set({ isLoading: false, error: "Failed to load dashboard." });
      return;
    }
    set({
      payload: data,
      isLoading: false,
      error: null,
      lastFetchedAt: new Date().toISOString(),
    });
  },

  reset: () => set({ ...INITIAL }),
}));

// ---- Documented selectors (external consumers only through these) ----

export const selectDashboardPayload = (s: DashboardState) => s.payload;
export const selectDashboardIsLoading = (s: DashboardState) => s.isLoading;
export const selectDashboardError = (s: DashboardState) => s.error;
export const selectDashboardLastFetchedAt = (s: DashboardState) =>
  s.lastFetchedAt;
