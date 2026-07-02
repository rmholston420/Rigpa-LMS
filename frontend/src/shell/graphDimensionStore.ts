/**
 * Shell graph-dimension store (Zustand) — Slice UI-3.
 *
 * Owns the shared 2D/3D toggle for every force-graph canvas in the app
 * (Knowsys BacklinkGraph, Gnosis ArgumentGraph). Lives in the shell (not a
 * plugin), mirroring `themeStore`'s pattern: a small `create()` store,
 * localStorage persistence, and documented selectors.
 *
 * Unlike the theme, the dimension needs no DOM attribute — the choice is read
 * directly by `DimensionalForceGraph`, which picks the 2D or 3D renderer. The
 * value is persisted to `localStorage` under `rigpa-graph-dimension`; the
 * store hydrates from it eagerly so a returning user's preference is honoured
 * on first render.
 *
 * The same store also carries a dev/verification `demo` flag (persisted under
 * `rigpa-graph-demo`, default off): when on, graph views render a dense demo
 * dataset (see `demoGraph.ts`) purely at view time so 3D rotate/zoom can be
 * verified without waiting on sparse live data.
 */
import { create } from "zustand";

export type GraphDimension = "2d" | "3d";

export const GRAPH_DIMENSION_STORAGE_KEY = "rigpa-graph-dimension";
export const GRAPH_DEMO_STORAGE_KEY = "rigpa-graph-demo";

function readPersistedDimension(): GraphDimension | null {
  try {
    const value = localStorage.getItem(GRAPH_DIMENSION_STORAGE_KEY);
    return value === "2d" || value === "3d" ? value : null;
  } catch {
    return null;
  }
}

function persistDimension(dimension: GraphDimension): void {
  try {
    localStorage.setItem(GRAPH_DIMENSION_STORAGE_KEY, dimension);
  } catch {
    // localStorage may be unavailable (private mode / SSR); the in-memory
    // store still drives the current session's dimension.
  }
}

function readPersistedDemo(): boolean {
  try {
    return localStorage.getItem(GRAPH_DEMO_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

function persistDemo(demo: boolean): void {
  try {
    localStorage.setItem(GRAPH_DEMO_STORAGE_KEY, demo ? "true" : "false");
  } catch {
    // localStorage may be unavailable (private mode / SSR); the in-memory
    // store still drives the current session's choice.
  }
}

/** Resolve the dimension to use on first load: stored choice, else 2D. */
function resolveInitialDimension(): GraphDimension {
  return readPersistedDimension() ?? "2d";
}

export interface GraphDimensionState {
  namespace: "graph-dimension";
  dimension: GraphDimension;
  /** Dev/verification affordance: render the demo dataset in graph views. */
  demo: boolean;
  /** Set an explicit dimension and persist it. */
  setDimension: (dimension: GraphDimension) => void;
  /** Flip between 2D and 3D. */
  toggleDimension: () => void;
  /** Set the demo-data flag and persist it. */
  setDemo: (demo: boolean) => void;
  /** Flip the demo-data flag. */
  toggleDemo: () => void;
}

export const useGraphDimensionStore = create<GraphDimensionState>(
  (set, get) => ({
    namespace: "graph-dimension",
    // Resolve eagerly so the initial render already matches the persisted
    // choice (no 2D→3D flash for returning 3D users).
    dimension: resolveInitialDimension(),
    demo: readPersistedDemo(),

    setDimension: (dimension) => {
      persistDimension(dimension);
      set({ dimension });
    },

    toggleDimension: () => {
      get().setDimension(get().dimension === "3d" ? "2d" : "3d");
    },

    setDemo: (demo) => {
      persistDemo(demo);
      set({ demo });
    },

    toggleDemo: () => {
      get().setDemo(!get().demo);
    },
  }),
);

// ---- Documented selectors (external consumers only through these) ----

export const selectGraphDimension = (s: GraphDimensionState) => s.dimension;

export const selectGraphDemo = (s: GraphDimensionState) => s.demo;
